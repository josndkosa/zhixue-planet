"""爬取 AI 学习资源内容，生成前端数据文件"""
import json
import os
import re
import time
import requests
from pathlib import Path

OUTPUT_DIR = Path(__file__).parent.parent.parent / "frontend" / "src" / "data" / "learning"
GITHUB_HEADERS = {"Accept": "application/vnd.github.v3+json"}
REQUEST_TIMEOUT = 30
BILIBILI_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Referer": "https://www.bilibili.com",
}


def fetch_github_readme(owner: str, repo: str, branch: str = "main") -> str:
    """从 GitHub 仓库获取 README.md 内容"""
    urls = [
        f"https://raw.githubusercontent.com/{owner}/{repo}/{branch}/README.md",
        f"https://raw.githubusercontent.com/{owner}/{repo}/master/README.md",
    ]
    for url in urls:
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                return resp.text
        except Exception:
            continue
    return ""


def fetch_github_readme_cn(owner: str, repo: str) -> str:
    """获取中文 README"""
    urls = [
        f"https://raw.githubusercontent.com/{owner}/{repo}/main/README_CN.md",
        f"https://raw.githubusercontent.com/{owner}/{repo}/main/README.zh-CN.md",
        f"https://raw.githubusercontent.com/{owner}/{repo}/master/README_CN.md",
    ]
    for url in urls:
        try:
            resp = requests.get(url, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                return resp.text
        except Exception:
            continue
    return ""


def fetch_url_text(url: str) -> str:
    """通用 URL 文本抓取"""
    try:
        resp = requests.get(url, timeout=REQUEST_TIMEOUT, headers={"User-Agent": "Mozilla/5.0"})
        if resp.status_code == 200:
            return resp.text
    except Exception:
        pass
    return ""


def fetch_bilibili_info(bvid: str) -> dict:
    """通过 B站 API 获取视频元数据"""
    api_url = f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}"
    try:
        resp = requests.get(api_url, headers=BILIBILI_HEADERS, timeout=REQUEST_TIMEOUT)
        if resp.status_code == 200:
            data = resp.json()
            if data.get("code") == 0:
                info = data["data"]
                return {
                    "title": info.get("title", ""),
                    "description": info.get("desc", ""),
                    "owner": info.get("owner", {}).get("name", ""),
                    "play": info.get("stat", {}).get("view", 0),
                    "like": info.get("stat", {}).get("like", 0),
                    "duration": info.get("duration", 0),
                    "pages": info.get("videos", 1),
                    "cid": info.get("cid", 0),
                    "aid": info.get("aid", 0),
                }
    except Exception as e:
        print(f"    B站 API 失败 ({bvid}): {e}")
    return {}


def strip_html_tags(html: str) -> str:
    """去除 HTML 标签，保留纯文本"""
    html = re.sub(r'<(script|style)[^>]*>.*?</\1>', '', html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r'<br\s*/?>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<p[^>]*>', '\n\n', html, flags=re.IGNORECASE)
    html = re.sub(r'</p>', '', html, flags=re.IGNORECASE)
    html = re.sub(r'<h([1-6])[^>]*>', lambda m: '\n' + '#' * int(m.group(1)) + ' ', html, flags=re.IGNORECASE)
    html = re.sub(r'</h[1-6]>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<li[^>]*>', '\n- ', html, flags=re.IGNORECASE)
    html = re.sub(r'<tr[^>]*>', '\n', html, flags=re.IGNORECASE)
    html = re.sub(r'<td[^>]*>', ' | ', html, flags=re.IGNORECASE)
    html = re.sub(r'<th[^>]*>', ' | ', html, flags=re.IGNORECASE)
    html = re.sub(r'<blockquote[^>]*>', '\n> ', html, flags=re.IGNORECASE)
    html = re.sub(r'<[^>]+>', '', html)
    html = html.replace('&amp;', '&').replace('&lt;', '<').replace('&gt;', '>').replace('&quot;', '"').replace('&#39;', "'").replace('&nbsp;', ' ')
    html = re.sub(r'\n{3,}', '\n\n', html)
    return html.strip()


def truncate_md(content: str, max_lines: int = 5000) -> str:
    """截取 markdown 前 N 行（默认不限制）"""
    lines = content.split("\n")
    if len(lines) > max_lines:
        return "\n".join(lines[:max_lines]) + "\n\n> *(内容较长，已截取前 {} 行。点击原文链接查看完整内容。)*".format(max_lines)
    return content


def clean_content(content: str) -> str:
    """清理内容中的 HTML 标签"""
    if '<' in content and '>' in content:
        content = strip_html_tags(content)
    return content.strip()


def build_lesson(lesson_id: str, title: str, description: str, source: str, url: str,
                 duration: str, level: str, content_type: str, raw_content: str) -> dict:
    return {
        "id": lesson_id,
        "title": title,
        "description": description,
        "source": source,
        "url": url,
        "duration": duration,
        "level": level,
        "type": content_type,
        "content": clean_content(raw_content),
    }


def build_course(course_id: str, title: str, description: str, lessons: list) -> dict:
    return {
        "id": course_id,
        "title": title,
        "description": description,
        "lessons": lessons,
    }


def scrape_github_repo(course_id: str, owner: str, repo: str, lesson_id: str,
                        title: str, description: str, source: str, url: str,
                        duration: str, level: str, content_type: str = "document") -> dict:
    """爬取一个 GitHub 仓库的内容"""
    print(f"  爬取: {title} ({owner}/{repo})")
    content = fetch_github_readme(owner, repo) or fetch_github_readme_cn(owner, repo)

    if not content:
        try:
            api_url = f"https://api.github.com/repos/{owner}/{repo}"
            resp = requests.get(api_url, headers=GITHUB_HEADERS, timeout=REQUEST_TIMEOUT)
            if resp.status_code == 200:
                data = resp.json()
                content = f"# {data.get('name', repo)}\n\n{data.get('description', '')}\n\n"
                content += f"Stars: {data.get('stargazers_count', 0)} | "
                content += f"Language: {data.get('language', 'N/A')} | "
                content += f"Topics: {', '.join(data.get('topics', []))}\n\n"
                content += f"> 完整内容请访问: [{url}]({url})"
        except Exception:
            pass

    if not content:
        content = f"# {title}\n\n{description}\n\n> 无法自动抓取仓库内容，请访问: [{url}]({url})"

    return build_lesson(lesson_id, title, description, source, url, duration, level, content_type, truncate_md(content))


def scrape_web_page(url: str, lesson_id: str, title: str,
                    description: str, source: str, duration: str, level: str,
                    content_type: str = "document") -> dict:
    """爬取普通网页"""
    print(f"  爬取: {title} ({url})")
    content = fetch_url_text(url)

    if content and len(content) > 100:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(content, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside", "iframe"]):
                tag.decompose()
            main = soup.find("main") or soup.find("article") or soup.find("div", class_="content") or soup.find("div", id="content")
            if main:
                text = main.get_text(separator="\n", strip=True)
            else:
                text = soup.get_text(separator="\n", strip=True)
            text = re.sub(r'\n{3,}', '\n\n', text)
            content = f"# {title}\n\n{text}\n\n> 完整内容请访问: [{url}]({url})"
        except ImportError:
            content = f"# {title}\n\n{description}\n\n> 完整内容请访问: [{url}]({url})"
    else:
        content = f"# {title}\n\n{description}\n\n> 完整内容请访问: [{url}]({url})"

    return build_lesson(lesson_id, title, description, source, url, duration, level, content_type, truncate_md(content))


def scrape_book_chapters(url: str, lesson_id: str, title: str,
                         description: str, source: str, duration: str, level: str,
                         content_type: str = "document") -> dict:
    """爬取在线书籍的目录和章节内容"""
    print(f"  爬取书籍: {title} ({url})")
    html = fetch_url_text(url)
    content = ""

    if html and len(html) > 500:
        try:
            from bs4 import BeautifulSoup
            soup = BeautifulSoup(html, "html.parser")
            for tag in soup(["script", "style", "nav", "footer", "header", "aside"]):
                tag.decompose()
            main = soup.find("main") or soup.find("article") or soup.find("div", class_="content") or soup.find("div", id="content") or soup.find("body")
            if main:
                text = main.get_text(separator="\n", strip=True)
            else:
                text = soup.get_text(separator="\n", strip=True)
            text = re.sub(r'\n{3,}', '\n\n', text)
            content = f"# {title}\n\n{text}\n\n> 完整内容请访问: [{url}]({url})"
        except ImportError:
            content = f"# {title}\n\n{description}\n\n> 完整内容请访问: [{url}]({url})"
    else:
        content = f"# {title}\n\n{description}\n\n> 无法自动抓取内容，请访问: [{url}]({url})"

    return build_lesson(lesson_id, title, description, source, url, duration, level, content_type, truncate_md(content))


def scrape_video_page(url: str, lesson_id: str, title: str, description: str,
                      source: str, duration: str, level: str) -> dict:
    """处理视频资源 - 生成嵌入页，B站视频自动获取详细信息"""
    print(f"  处理视频: {title} ({source})")

    embed_html = ""
    real_title = title
    real_desc = description
    real_duration = duration

    if "bilibili.com/video/" in url:
        bv_match = re.search(r'BV\w+', url)
        if bv_match:
            bvid = bv_match.group()
            info = fetch_bilibili_info(bvid)
            if info:
                real_title = info.get("title") or title
                real_desc = info.get("description") or description
                secs = info.get("duration", 0)
                if secs > 0:
                    mins = secs // 60
                    real_duration = f"{mins}分钟" if mins < 60 else f"{mins // 60}小时{mins % 60}分"
                owner = info.get("owner", "")
                play = info.get("play", 0)
                if owner:
                    real_desc = f"UP主: {owner} | 播放: {play:,}\n\n{real_desc}"
                print(f"    B站信息: {real_title} (播放:{play:,})")
            embed_html = f'<iframe src="https://player.bilibili.com/player.html?bvid={bvid}&page=1" '
            embed_html += 'scrolling="no" border="0" frameborder="0" framespacing="0" allowfullscreen="true" '
            embed_html += 'style="width:100%;height:500px;"></iframe>'
    elif "space.bilibili.com" in url:
        embed_html = f'<p>这是一个 B站 UP主 的系列课程，请前往观看完整视频列表。</p><p><a href="{url}" target="_blank">打开 B站 主页</a></p>'
    elif "youtube.com" in url or "youtu.be" in url:
        vid_match = re.search(r'(?:v=|be/)([\w-]+)', url)
        if vid_match:
            vid = vid_match.group(1)
            embed_html = f'<iframe src="https://www.youtube.com/embed/{vid}" '
            embed_html += 'frameborder="0" allowfullscreen '
            embed_html += 'style="width:100%;height:500px;"></iframe>'
    elif "edx.org" in url:
        embed_html = f'<p>这是一个 edX 在线课程，需要注册后学习。</p><p><a href="{url}" target="_blank">打开课程页面</a></p>'
    elif "coursera.org" in url:
        embed_html = f'<p>这是一个 Coursera 在线课程，可免费旁听。</p><p><a href="{url}" target="_blank">打开课程页面</a></p>'
    else:
        embed_html = f'<p>请前往原始链接观看视频。</p><p><a href="{url}" target="_blank">打开课程页面</a></p>'

    content = f"""# {real_title}

**来源**: {source}
**时长**: {real_duration}
**难度**: {level}

## 视频

{embed_html}

{real_desc}

---
> 原始链接: [{url}]({url})
"""
    return build_lesson(lesson_id, real_title, real_desc[:200], source, url, real_duration, level, "video", content)


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    # =============================================
    # AI 入门基础
    # =============================================
    print("\n=== AI 入门基础 ===")
    ai_basics = build_course("ai-basics", "AI 入门基础",
        "从零开始了解人工智能的核心概念、发展历程和应用领域。",
        [
            scrape_github_repo("ai-basics", "microsoft", "ai-for-beginners",
                "ai-ms", "微软 AI For Beginners — 12周系统入门课程",
                "微软官方的 AI 入门课程，包含 24 节课，涵盖符号AI、神经网络、计算机视觉、NLP、强化学习等。",
                "Microsoft GitHub", "https://github.com/microsoft/ai-for-beginners",
                "12周课程", "入门", "document"),

            build_lesson("ai-ng", "吴恩达 AI For Everyone — 非技术入门必看",
                "吴恩达的经典非技术 AI 入门课，适合所有人。6小时即可完成，无需编程背景。",
                "Coursera / Andrew Ng", "https://www.coursera.org/learn/ai-for-everyone",
                "6小时课程", "入门", "document",
                "# 吴恩达 AI For Everyone\n\n"
                "## 课程概述\n\n"
                "这是吴恩达（Andrew Ng）为非技术背景人士设计的 AI 入门课程，"
                "帮助每个人理解 AI 的基本概念、能力和局限性。\n\n"
                "## 你会学到什么\n\n"
                "1. **AI 术语的含义** — AI、机器学习、深度学习、数据科学的区别\n"
                "2. **AI 能做什么和不能做什么** — 现实期望\n"
                "3. **如何在你的组织中应用 AI** — 识别 AI 机会\n"
                "4. **构建 AI 项目的工作流程** — 从数据到部署\n"
                "5. **AI 伦理与社会影响** — 偏见、公平性、隐私\n\n"
                "## 适合人群\n\n"
                "- 产品经理、管理者、创业者\n"
                "- 想了解 AI 的非技术从业者\n"
                "- 想要转行 AI 领域的任何人\n\n"
                "> 可在 Coursera 免费旁听（audit），无需付费。"),

            scrape_github_repo("ai-basics", "datawhalechina", "open-ai-general-course",
                "ai-datawhale", "Datawhale x 浙大 OPEN AI 通识课",
                "Datawhale 与浙江大学合作的 AI 通识课程，提供零基础版和有编程基础版两个版本。",
                "Datawhale GitHub", "https://github.com/datawhalechina/open-ai-general-course",
                "完整课程", "入门", "document"),

            # 替换: 书籍 — 数学基础
            scrape_book_chapters("https://mml-book.github.io/",
                "ai-math-mml", "Mathematics for Machine Learning — 机器学习数学基础",
                "Imperial College 出版的免费教材，系统覆盖机器学习所需的线性代数、微积分、概率论。",
                "Imperial College", "在线书籍", "中级", "document"),

            # 替换: 书籍 — Python 编程入门
            scrape_web_page("https://www.liaoxuefeng.com/wiki/1016959663602400",
                "ai-python", "廖雪峰 Python 教程 — 零基础入门",
                "最流行的 Python 中文教程，从基础语法到面向对象、IO、网络编程全覆盖。",
                "廖雪峰", "在线教程", "入门", "document"),

            scrape_video_page("https://www.bilibili.com/video/BV1GoYPziEfo/",
                "ai-v1", "清华大佬 268集 AI 天花板教程（2025）",
                "2025 最新版 AI 教程，从 Python 基础到深度学习，清华大佬主讲。",
                "B站", "268集", "入门"),

            scrape_video_page("https://www.bilibili.com/video/BV1Wv411h7kN/",
                "ai-v2", "吴恩达 AI For Everyone 中文字幕版",
                "吴恩达经典 AI 入门课的中文翻译版，适合非技术背景学习者。",
                "B站", "6小时", "入门"),

            scrape_video_page("https://www.bilibili.com/video/BV1Pt4y1S7Uu/",
                "ai-v3", "浙大 胡浩基 机器学习导论 全套",
                "浙江大学胡浩基老师的机器学习课程，讲解清晰，适合入门。",
                "B站", "完整学期", "入门"),
        ])

    # =============================================
    # 机器学习
    # =============================================
    print("\n=== 机器学习 ===")
    machine_learning = build_course("machine-learning", "机器学习",
        "系统学习监督学习、无监督学习、强化学习等经典机器学习算法及其实践应用。",
        [
            build_lesson("ml-ng", "吴恩达《机器学习》— 斯坦福经典 CS229",
                "最经典的机器学习课程，培养了无数 ML 工程师。覆盖线性回归、逻辑回归、SVM、神经网络、K-Means 等核心算法。",
                "Coursera / Stanford", "https://www.coursera.org/learn/machine-learning",
                "11周课程", "入门", "document",
                "# 吴恩达《机器学习》CS229\n\n"
                "## 为什么这是必学课程\n\n"
                "Andrew Ng 的机器学习课程是全球最受欢迎的 ML 入门课，"
                "已有超过 500 万人注册。课程以数学推导为主，让你真正理解算法原理。\n\n"
                "## 课程大纲\n\n"
                "1. **线性回归** — 梯度下降、正规方程\n"
                "2. **逻辑回归** — 分类、决策边界、正则化\n"
                "3. **神经网络** — 前向传播、反向传播\n"
                "4. **支持向量机 (SVM)** — 最大间隔分类器、核方法\n"
                "5. **无监督学习** — K-Means、PCA 降维\n"
                "6. **异常检测** — 高斯分布、推荐系统\n"
                "7. **学习建议** — 偏差/方差、学习曲线、误差分析\n\n"
                "## Python 版作业\n\n"
                "社区有完整的 Python 版本作业：\n"
                "- [coursera-ml-py](https://github.com/dibgerge/ml-coursera-python-assignments)\n\n"
                "> 可在 Coursera 免费旁听。建议配合 Python 版作业学习。"),

            scrape_web_page("https://developers.google.com/machine-learning/crash-course",
                "ml-google", "Google 机器学习速成课程",
                "Google 官方的 ML 入门课程，15 小时包含视频讲座 + Colab 实验。",
                "Google Developers", "15小时", "入门", "document"),

            # 新增: 书籍 — 统计学习方法配套代码
            scrape_github_repo("machine-learning", "WenDesi", "lihang-book",
                "ml-book-lihang", "《统计学习方法》李航 — Python 代码实现",
                "李航《统计学习方法》全书算法的 Python 实现，涵盖感知机、SVM、决策树、AdaBoost、EM、HMM、CRF。",
                "GitHub", "https://github.com/WenDesi/lihang-book",
                "在线书籍", "中级", "document"),

            # 新增: 书籍 — 机器学习实战
            scrape_github_repo("machine-learning", "ageron", "handson-ml2",
                "ml-practice", "《Hands-On ML》Aurelien Geron — Scikit-Learn + TF2 实战",
                "最流行的机器学习实战教材，用 Scikit-Learn 和 TensorFlow 2 从零实现经典 ML/DL 算法。",
                "GitHub", "https://github.com/ageron/handson-ml2",
                "在线书籍", "中级", "document"),

            scrape_video_page("https://www.bilibili.com/video/BV1FT4y1E74V",
                "ml-v1", "吴恩达 机器学习专项课程 中文版",
                "吴恩达机器学习课程的中文翻译版，包含完整字幕。",
                "B站", "30+小时", "中级"),

            scrape_video_page("https://www.bilibili.com/video/BV1JE411g7XF/",
                "ml-v2", "林轩田 机器学习基石 + 技法 全套",
                "台湾大学林轩田教授的经典 ML 课程，理论深度极高。",
                "B站", "完整课程", "中级"),

            scrape_video_page("https://www.bilibili.com/video/BV1qU4y1T7Vp/",
                "ml-v3", "机器学习 白板推导系列（B站最火 ML 数学推导）",
                "从零推导所有经典机器学习算法的数学原理。",
                "B站", "完整系列", "高级"),
        ])

    # =============================================
    # 深度学习
    # =============================================
    print("\n=== 深度学习 ===")
    deep_learning = build_course("deep-learning", "深度学习",
        "深入学习神经网络、CNN、RNN、Transformer 等深度学习架构与训练技巧。",
        [
            # 书籍: Deep Learning 经典教材
            scrape_book_chapters("https://www.deeplearningbook.org/",
                "dl-book", "Deep Learning — Goodfellow 经典深度学习教材",
                "Ian Goodfellow、Yoshua Bengio、Aaron Courville 合著的深度学习领域权威教材，理论基础完备。",
                "deeplearningbook.org", "在线书籍", "中级", "document"),

            scrape_web_page("https://zh.d2l.ai/",
                "dl-d2l", "李沐《动手学深度学习》PyTorch 版",
                "亚马逊前首席科学家李沐的经典教材，理论与实践完美结合。在线免费阅读，配套 100+ 集视频。",
                "d2l.ai", "在线书籍", "入门", "document"),

            # 书籍: 神经网络与深度学习
            scrape_github_repo("deep-learning", "mnielsen", "neural-networks-and-deep-learning",
                "dl-nndl", "Michael Nielsen《神经网络与深度学习》代码实现",
                "深度学习经典入门书籍的配套代码，用 Python 实现神经网络、反向传播、卷积网络等。",
                "GitHub", "https://github.com/mnielsen/neural-networks-and-deep-learning",
                "在线书籍", "入门", "document"),

            build_lesson("dl-karpathy", "Andrej Karpathy Zero to Hero — 从零实现 GPT",
                "前 Tesla AI 总监、OpenAI 创始成员的深度学习实战系列，从反向传播到 GPT。",
                "YouTube", "https://www.youtube.com/playlist?list=PLAqhIrjkxbuWI23v9cThsA9GvCAUhRvKZ",
                "系列教程", "高级", "document",
                "# Andrej Karpathy: Neural Networks Zero to Hero\n\n"
                "## 课程列表\n\n"
                "1. **micrograd** — 从零实现反向传播引擎\n"
                "2. **makemore Part 1-5** — 字符级语言模型\n"
                "3. **GPT from scratch** — 从零构建 GPT\n\n"
                "## 为什么必看\n\n"
                "- 代码逐行手写，没有黑箱\n"
                "- 极其深入，适合真正想搞懂原理的人\n"
                "- 前置要求：Python + 基本微积分"),

            scrape_github_repo("deep-learning", "datawhalechina", "thorough-pytorch",
                "dl-datawhale", "Datawhale《深入浅出 PyTorch》",
                "Datawhale 社区出品的 PyTorch 中文教程，从基础到进阶，适合组队学习。",
                "Datawhale", "https://datawhalechina.github.io/thorough-pytorch/",
                "在线书籍", "中级", "document"),

            scrape_video_page("https://www.bilibili.com/video/BV1hE411t7RN",
                "dl-v1", "土堆 PyTorch 教程 — B站最热深度学习入门",
                "B站最受欢迎的 PyTorch 入门教程，通俗易懂，零基础可学。",
                "B站", "20+小时", "入门"),

            scrape_video_page("https://space.bilibili.com/1567748478/channel/seriesdetail?sid=358497",
                "dl-v2", "李沐《动手学深度学习》精讲",
                "李沐亲自录制，逐章精讲《动手学深度学习》，100+集完整覆盖。",
                "B站", "100+集", "中级"),

            scrape_video_page("https://www.bilibili.com/video/BV1B34y1E7EU/",
                "dl-v3", "李宏毅 2024 深度学习课程（最新完整版）",
                "台湾大学李宏毅教授的深度学习课程，2024版含 Transformer、LLM 等前沿内容。",
                "B站", "完整学期", "中级"),
        ])

    # =============================================
    # NLP & 大模型
    # =============================================
    print("\n=== NLP & 大模型 ===")
    nlp = build_course("nlp", "自然语言处理 & 大模型",
        "掌握文本处理、词向量、Transformer、LLM、RAG、Agent 等 NLP 与前沿大模型技术。",
        [
            # 书籍: NLP 经典教材
            scrape_github_repo("nlp", "graykode", "nlp-tutorial",
                "nlp-book", "NLP Tutorial — 从零实现 Transformer、BERT、GPT",
                "用 Python 从零实现 NLP 核心模型：Transformer、BERT、GPT，代码简洁易懂。",
                "GitHub", "https://github.com/graykode/nlp-tutorial",
                "在线教程", "中级", "document"),

            scrape_web_page("https://web.stanford.edu/class/cs224n/",
                "nlp-cs224n", "斯坦福 CS224N NLP with Deep Learning（2024）",
                "斯坦福大学的经典 NLP 课程，由 Christopher Manning 教授主讲。",
                "Stanford", "完整课程", "高级", "document"),

            scrape_github_repo("nlp", "microsoft", "generative-ai-for-beginners",
                "nlp-llm-ms", "微软 Generative AI for Beginners（21节课）",
                "微软出品的生成式 AI 入门课程，21节课系统学习 GenAI，支持 40+ 种语言。",
                "Microsoft GitHub", "https://github.com/microsoft/generative-ai-for-beginners",
                "21节课", "入门", "document"),

            scrape_github_repo("nlp", "CJH1970", "-ai-",
                "nlp-cookbook", "吴恩达 LLM Cookbook 中文版（11门课）",
                "吴恩达大模型系列课程的完整中文翻译版，包含 11 门课程的文本翻译和代码复现。",
                "GitHub 中文翻译", "https://github.com/CJH1970/-ai-",
                "11门课", "中级", "document"),

            scrape_web_page("https://www.deeplearning.ai/short-courses/chatgpt-prompt-engineering-for-developers/",
                "nlp-prompt-ng", "吴恩达 ChatGPT Prompt Engineering 开发者指南",
                "吴恩达与 OpenAI 合作的提示工程课程，1.5小时掌握高效使用 ChatGPT 的核心技巧。",
                "DeepLearning.AI", "1.5小时", "入门", "document"),

            scrape_video_page("https://www.bilibili.com/video/BV1UG411p7zv",
                "nlp-v1", "李宏毅 2024 多模态大模型课程",
                "台湾大学李宏毅教授的机器学习课程，2024 版新增大量多模态大模型内容。",
                "B站", "完整学期", "中级"),

            scrape_video_page("https://www.bilibili.com/video/BV1ePCWY6EUX/",
                "nlp-v2", "清华大佬 748集 AI大模型 LLM+RAG 实战",
                "2025 最新大模型全套教程，涵盖 LLM、RAG、GPT、微调等所有核心技术。",
                "B站", "748集", "入门"),

            scrape_video_page("https://www.bilibili.com/video/BV1K65LzGEaR/",
                "nlp-v3", "2025 最新 RAG 大模型实战 保姆级教程",
                "RAG 检索增强生成完整教程，从理论到实践，包含 Graph RAG 等高级主题。",
                "B站", "60+集", "中级"),
        ])

    # =============================================
    # 计算机视觉
    # =============================================
    print("\n=== 计算机视觉 ===")
    computer_vision = build_course("computer-vision", "计算机视觉",
        "学习图像分类、目标检测、图像分割、GAN 等视觉领域核心技术与应用。",
        [
            # 书籍: CV 经典教材
            scrape_book_chapters("https://szeliski.org/Book/",
                "cv-book", "Richard Szeliski《Computer Vision: Algorithms and Applications》",
                "计算机视觉领域最权威的教材之一，系统覆盖从图像处理到 3D 重建的完整知识体系。",
                "Springer", "在线书籍", "高级", "document"),

            scrape_web_page("https://cs231n.stanford.edu/",
                "cv-cs231n", "斯坦福 CS231N 计算机视觉（2025）",
                "斯坦福的经典 CV 课程，由李飞飞团队打造，是计算机视觉领域的必学课程。",
                "Stanford", "完整课程", "高级", "document"),

            scrape_github_repo("computer-vision", "ultralytics", "ultralytics",
                "cv-detect", "YOLO 系列论文精读：从 V1 到 V10",
                "YOLO 目标检测算法的完整演进史，Ultralytics 官方仓库。",
                "Ultralytics GitHub", "https://github.com/ultralytics/ultralytics",
                "系列文章", "高级", "document"),

            scrape_github_repo("computer-vision", "facebookresearch", "segment-anything",
                "cv-segment", "图像分割综述：U-Net、Mask R-CNN、SAM",
                "Meta 的 Segment Anything Model (SAM)，图像分割领域的里程碑。",
                "Meta Research", "https://github.com/facebookresearch/segment-anything",
                "系列教程", "高级", "document"),

            scrape_github_repo("computer-vision", "soumith", "ganhacks",
                "cv-gan", "GAN 生成对抗网络经典论文与实现",
                "从 GAN 到 StyleGAN 的演进之路，包含经典论文解读与代码实现。",
                "GitHub", "https://github.com/soumith/ganhacks",
                "系列教程", "高级", "document"),

            scrape_video_page("https://www.bilibili.com/video/BV1KgBKBsELm/",
                "cv-v1", "草履虫都会 OpenCV+YOLO 实时目标检测",
                "从零开始学 OpenCV 和 YOLO，适合毕设和入门。",
                "B站", "完整项目", "入门"),

            scrape_video_page("https://www.bilibili.com/video/BV1GuWJzHEgL/",
                "cv-v2", "计算机视觉十天从入门到起飞（2025）",
                "2025 最新 CV 教程，涵盖 YOLOv8/v10、姿态估计、人脸识别等。",
                "B站", "30天项目", "入门"),

            scrape_video_page("https://www.bilibili.com/video/BV1ibnBzzEUw/",
                "cv-v3", "OpenCV 学堂 2024 CV 系统学习（含 YOLOv8）",
                "系统学习 OpenCV + 深度学习 CV，含 150+ 节精讲。",
                "B站", "完整课程", "中级"),
        ])

    # =============================================
    # 推荐与搜索系统
    # =============================================
    print("\n=== 推荐与搜索系统 ===")
    recommend = build_course("recommend-search", "推荐与搜索系统",
        "了解推荐系统算法、搜索引擎原理、排序模型等工业级 AI 应用。",
        [
            # 书籍: 推荐系统实战
            scrape_github_repo("recommend-search", "NicolasHug", "Surprise",
                "search-book", "Surprise — Python 推荐系统库（文档 + 教程）",
                "Python 推荐系统库 Surprise 的官方文档和教程，涵盖协同过滤、SVD、KNN 等算法。",
                "GitHub", "https://github.com/NicolasHug/Surprise",
                "在线教程", "中级", "document"),

            scrape_web_page("https://developers.google.com/machine-learning/recommendation",
                "rec-google", "Google 推荐系统官方课程",
                "Google 官方的推荐系统课程，覆盖协同过滤、矩阵分解、深度推荐等核心主题。",
                "Google Developers", "在线课程", "入门", "document"),

            scrape_github_repo("recommend-search", "machinelearningzuu", "MLOPS_101-TikTok_like_RecSys",
                "rec-practice", "MLOps 101: TikTok 级实时推荐系统（4阶段架构）",
                "从零构建工业级推荐系统，双塔模型 + 4阶段架构，包含召回、排序、重排全流程。",
                "GitHub", "https://github.com/machinelearningzuu/MLOPS_101-TikTok_like_RecSys",
                "5节课", "高级", "document"),

            scrape_github_repo("recommend-search", "doocs", "advanced-java",
                "search-intro", "搜索引擎原理：倒排索引与向量检索",
                "搜索引擎核心原理讲解，从倒排索引到现代向量检索技术。",
                "GitHub", "https://github.com/doocs/advanced-java",
                "系列文章", "中级", "document"),

            scrape_video_page("https://www.bilibili.com/video/BV1LbJrzVEsd/",
                "rec-v1", "北大王树森教授《推荐系统实战》",
                "北大王树森教授的推荐系统课程，涵盖召回、排序、冷启动、AB测试全链路。",
                "B站", "28集", "高级"),

            scrape_video_page("https://www.bilibili.com/video/BV1MpmXYREY1/",
                "rec-v2", "AI技术星球 80集推荐系统：协同过滤+DeepFM",
                "从协同过滤到 DeepFM，80+集超详细推荐系统教程。",
                "B站", "80+集", "入门"),

            scrape_video_page("https://www.bilibili.com/video/BV1CM6PYsEnX/",
                "rec-v3", "迪哥推荐系统入门到实战（音乐/电影推荐）",
                "通俗易懂的推荐系统入门教程，包含多个实战项目。",
                "B站", "完整课程", "入门"),
        ])

    # =============================================
    # 写入 JSON 文件
    # =============================================
    all_courses = [ai_basics, machine_learning, deep_learning, nlp, computer_vision, recommend]

    for course in all_courses:
        filename = f"{course['id']}.json"
        filepath = OUTPUT_DIR / filename
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(course, f, ensure_ascii=False, indent=2)
        print(f"  已生成: {filename} ({len(course['lessons'])} 节课)")

    print(f"\n完成! 共生成 {len(all_courses)} 个课程模块，"
          f"{sum(len(c['lessons']) for c in all_courses)} 个课程项目。")
    print(f"输出目录: {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
