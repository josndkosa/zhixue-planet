"""种子数据 - 从JSON文件导入题库、课程与典型学习者演示画像"""
from datetime import datetime, timedelta
import json
import os
from sqlalchemy import select, func
from app.db import async_session
from app.models.exam import ExamQuestion, ExamRecord
from app.models.course import Course, CourseLesson
from app.models.user import User
from app.models.profile import StudentProfile, ProfileDimension
from app.models.learning import LearningPath, LearningRecord
from app.models.resource import LearningResource
from app.core.security import hash_password

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))


async def seed_exam_questions():
    """从JSON导入考试题目（仅在表为空时执行）"""
    async with async_session() as session:
        count = await session.scalar(select(func.count()).select_from(ExamQuestion))
        if count and count > 0:
            return

        json_path = os.path.join(PROJECT_ROOT, "frontend", "src", "data", "exam-questions.json")
        if not os.path.exists(json_path):
            print(f"[WARN] 题库文件不存在: {json_path}")
            return

        with open(json_path, "r", encoding="utf-8") as f:
            questions = json.load(f)

        for q in questions:
            answer = q.get("answer")
            if answer is None:
                answer = q.get("sampleAnswer", "")
            session.add(ExamQuestion(
                id=q["id"],
                course_id=q["courseId"],
                course_name=q["courseName"],
                dimension=q["dimension"],
                type=q["type"],
                difficulty=q["difficulty"],
                question=q["question"],
                options=q.get("options"),
                answer=answer,
                keywords=q.get("keywords"),
                sample_answer=q.get("sampleAnswer"),
            ))

        await session.commit()
        print(f"[OK] 已导入 {len(questions)} 道考试题目")


async def seed_courses():
    """从JSON导入课程和课时（仅在表为空时执行）"""
    async with async_session() as session:
        count = await session.scalar(select(func.count()).select_from(Course))
        if count and count > 0:
            return

        learning_dir = os.path.join(PROJECT_ROOT, "frontend", "src", "data", "learning")
        if not os.path.isdir(learning_dir):
            print(f"[WARN] 课程目录不存在: {learning_dir}")
            return

        course_files = [
            "ai-basics.json", "python-basics.json", "data-structures.json",
            "machine-learning.json", "deep-learning.json", "nlp.json",
            "computer-vision.json", "recommend-search.json",
        ]

        total_lessons = 0
        for filename in course_files:
            filepath = os.path.join(learning_dir, filename)
            if not os.path.exists(filepath):
                continue

            with open(filepath, "r", encoding="utf-8") as f:
                data = json.load(f)

            session.add(Course(
                id=data["id"],
                title=data["title"],
                description=data.get("description", ""),
            ))

            for i, lesson in enumerate(data.get("lessons", [])):
                session.add(CourseLesson(
                    id=lesson["id"],
                    course_id=data["id"],
                    title=lesson["title"],
                    description=lesson.get("description", ""),
                    source=lesson.get("source", ""),
                    url=lesson.get("url", ""),
                    duration=lesson.get("duration", ""),
                    level=lesson.get("level", ""),
                    type=lesson.get("type", ""),
                    content=lesson.get("content", ""),
                    sort_order=i,
                ))
                total_lessons += 1

        await session.commit()
        print(f"[OK] 已导入 {len(course_files)} 门课程, {total_lessons} 个课时")



_DEMO_LEARNERS = [
    {
        "username": "lmc",
        "password": "123",
        "major": "计算机科学与技术",
        "grade": "大三",
        "summary": "本科 CS 就业进阶型：具备扎实的 Python 与数据结构基础，偏好代码实操与原理推导并重，目标冲刺 AI 工程师实习与秋招。",
        "dimensions": [
            ("knowledge_level", "进阶（本科CS）", 0.90, "数据结构与算法测评正确率较高，已掌握 PyTorch 基础"),
            ("cognitive_style", "逻辑推导 + 工程验证", 0.88, "提问常关注复杂度、源码实现与实验对比"),
            ("learning_preference", "代码案例与实操指南", 0.92, "频繁请求 code_case 与系统搭建文档"),
            ("error_patterns", "偶发过拟合正则化细节混淆", 0.72, "深度学习调参题曾混淆 L1/L2 与 Dropout"),
            ("learning_pace", "高效快节奏（每周 10-12h）", 0.85, "近 7 日连续保持高频率课程与测评"),
            ("interest_areas", "深度学习、大模型 RAG、推荐系统", 0.90, "近期重点关注 Transformer 与检索增强"),
            ("strength_weakness", "强项：编程与机器学习；弱项：NLP 前沿理论", 0.84, "历次考试机器学习 90%+，NLP 75%"),
            ("motivation_type", "职业就业驱动（秋招冲刺）", 0.93, "学习目标聚焦面试高频考点与项目落地"),
        ],
        "exams": [
            {
                "id": "seed_lmc_exam_1",
                "days_ago": 14,
                "difficulty": "medium",
                "courses": ["ai-basics", "machine-learning"],
                "total_questions": 10,
                "correct_count": 7,
                "exam_score": 70.0,
                "posture_score": 82.0,
                "composite_score": 73.6,
                "dimension_scores": {
                    "AI 基础": {"correct": 4, "total": 5},
                    "机器学习": {"correct": 3, "total": 5},
                },
            },
            {
                "id": "seed_lmc_exam_2",
                "days_ago": 6,
                "difficulty": "medium",
                "courses": ["machine-learning", "deep-learning"],
                "total_questions": 10,
                "correct_count": 8,
                "exam_score": 80.0,
                "posture_score": 88.0,
                "composite_score": 82.4,
                "dimension_scores": {
                    "机器学习": {"correct": 5, "total": 5},
                    "深度学习": {"correct": 3, "total": 5},
                },
            },
            {
                "id": "seed_lmc_exam_3",
                "days_ago": 1,
                "difficulty": "hard",
                "courses": ["deep-learning", "nlp"],
                "total_questions": 10,
                "correct_count": 9,
                "exam_score": 90.0,
                "posture_score": 91.0,
                "composite_score": 90.3,
                "dimension_scores": {
                    "深度学习": {"correct": 5, "total": 5},
                    "自然语言处理": {"correct": 4, "total": 5},
                },
            },
        ],
        "paths": [
            {
                "title": "机器学习核心基础巩固",
                "description": "系统复盘监督学习、特征工程与模型评估核心知识（已完成示范路径）",
                "status": "completed",
                "progress": 100.0,
                "days_ago": 16,
                "steps": [
                    {"id": "s1", "title": "线性回归与梯度下降推导", "description": "掌握损失函数与参数更新流程", "estimatedTime": "45分钟", "completed": True},
                    {"id": "s2", "title": "过拟合与正则化方法对比", "description": "区分 L1、L2、交叉验证与早停策略", "estimatedTime": "50分钟", "completed": True},
                    {"id": "s3", "title": "模型评估指标综合实战", "description": "熟练使用 Precision/Recall/F1 与 AUC", "estimatedTime": "60分钟", "completed": True},
                ],
            },
            {
                "title": "大模型 RAG 与工程落地进阶",
                "description": "面向秋招 AI 工程岗的检索增强与微调实操路线",
                "status": "active",
                "progress": 50.0,
                "days_ago": 4,
                "steps": [
                    {"id": "s1", "title": "Transformer 注意力机制精读", "description": "手推 Self-Attention 缩放点积公式", "estimatedTime": "60分钟", "completed": True},
                    {"id": "s2", "title": "文本分块与 BM25+向量混合检索", "description": "搭建高召回检索流水线并评估 Recall@K", "estimatedTime": "90分钟", "completed": True},
                    {"id": "s3", "title": "LoRA 参数高效微调实验", "description": "在垂类指令集上对比微调前后效果", "estimatedTime": "2小时", "completed": False},
                    {"id": "s4", "title": "多智能体防幻觉审查设计", "description": "构建质疑-修正-终审闭环", "estimatedTime": "90分钟", "completed": False},
                ],
            },
        ],
        "records": [
            {"course_id": "deep-learning", "lesson_id": "dl-1", "title": "神经网络与反向传播", "course_name": "深度学习", "duration": 1800, "days_ago": 0},
            {"course_id": "nlp", "lesson_id": "nlp-1", "title": "词向量与注意力机制", "course_name": "自然语言处理", "duration": 2100, "days_ago": 1},
            {"course_id": "machine-learning", "lesson_id": "ml-1", "title": "监督学习与回归分类", "course_name": "机器学习", "duration": 1500, "days_ago": 3},
            {"course_id": "ai-basics", "lesson_id": "ai-1", "title": "人工智能概述", "course_name": "AI 基础", "duration": 1200, "days_ago": 5},
        ],
        "resources": [
            {
                "resource_type": "code_case",
                "title": "梯度下降与学习率对比实战（进阶版）",
                "difficulty": "hard",
                "chapter": "机器学习",
                "content": "## 实操案例：梯度下降与学习率对比\n\n### 核心要点\n- 当学习率过大时，损失函数可能在极小值两侧震荡甚至发散。\n- 当学习率过小时，收敛速度显著变慢。\n\n```python\ndef gradient_descent(lr=0.1, steps=20):\n    w = 5.0\n    for i in range(steps):\n        grad = 2 * w  # f(w) = w^2\n        w -= lr * grad\n    return round(w, 6)\n\nprint('lr=0.1 ->', gradient_descent(0.1))\nprint('lr=0.01 ->', gradient_descent(0.01))\n```\n\n> 参考来源：课程知识库 / 机器学习基础章节",
                "extra_data": {
                    "topic": "梯度下降与学习率对比",
                    "difficulty": "hard",
                    "adapt_mode": "advance",
                    "kb_sources": ["ai_intro / 梯度下降与优化"],
                    "review": {"status": "pass", "reasons": [], "evidence": ["ai_intro / 梯度下降与优化"]},
                    "debate": {
                        "summary": "发现 1 处需补充收敛边界条件",
                        "challenges": [
                            {
                                "risk": "medium",
                                "quote": "学习率越大收敛越快",
                                "issue": "未明确说明学习率超过稳定阈值时会震荡发散。",
                            }
                        ],
                    },
                    "pipeline": [
                        {"agent": "resource", "action": "generate", "status": "success", "summary": "生成代码实操案例：梯度下降与学习率对比"},
                        {"agent": "challenge", "action": "critique", "status": "found", "summary": "质疑 1 条：发现 1 处需补充收敛边界条件"},
                        {"agent": "resource", "action": "rebut", "status": "success", "summary": "据 1 条质疑修正"},
                        {"agent": "review", "action": "verify", "status": "pass", "summary": "pass："},
                    ],
                },
            }
        ],
    },
    {
        "username": "zxl",
        "password": "123",
        "major": "机械电子工程",
        "grade": "大二",
        "summary": "非 CS 工科零基础循序渐进型：具备工科数学基础但缺乏系统编程经验，偏好生活化类比与图文分步讲解。",
        "dimensions": [
            ("knowledge_level", "入门（非 CS 跨专业）", 0.86, "入学诊断显示 Python 语法与机器学习概念刚起步"),
            ("cognitive_style", "视觉形象 + 类比理解", 0.89, "对公式堆砌易产生畏难情绪，需要直观示例"),
            ("learning_preference", "通俗讲解文档与思维导图", 0.90, "偏好图文结合与分步实操入门指南"),
            ("error_patterns", "概念术语混淆、数学公式到代码映射困难", 0.78, "基础题中常混淆训练集与测试集作用"),
            ("learning_pace", "稳健循序渐进（每周 5-6h）", 0.82, "单次学习时长约 25-35 分钟"),
            ("interest_areas", "AI 基础、智能制造与计算机视觉入门", 0.80, "希望将 AI 应用于专业课程实验"),
            ("strength_weakness", "强项：逻辑耐心与物理直觉；弱项：编程与算法", 0.83, "考试显示基础概念进步明显，编码题偏弱"),
            ("motivation_type", "兴趣拓展与跨学科赋能", 0.84, "希望循序渐进建立信心完成首个小项目"),
        ],
        "exams": [
            {
                "id": "seed_zxl_exam_1",
                "days_ago": 10,
                "difficulty": "easy",
                "courses": ["ai-basics", "python-basics"],
                "total_questions": 10,
                "correct_count": 4,
                "exam_score": 40.0,
                "posture_score": 76.0,
                "composite_score": 50.8,
                "dimension_scores": {
                    "AI 基础": {"correct": 2, "total": 5},
                    "Python 基础": {"correct": 2, "total": 5},
                },
            },
            {
                "id": "seed_zxl_exam_2",
                "days_ago": 2,
                "difficulty": "easy",
                "courses": ["ai-basics", "python-basics"],
                "total_questions": 10,
                "correct_count": 6,
                "exam_score": 60.0,
                "posture_score": 84.0,
                "composite_score": 67.2,
                "dimension_scores": {
                    "AI 基础": {"correct": 4, "total": 5},
                    "Python 基础": {"correct": 2, "total": 5},
                },
            },
        ],
        "paths": [
            {
                "title": "零基础 AI 认知启蒙路径",
                "description": "用通俗类比建立人工智能与数据科学全景认知（已完成）",
                "status": "completed",
                "progress": 100.0,
                "days_ago": 12,
                "steps": [
                    {"id": "s1", "title": "什么是人工智能、机器学习与深度学习", "description": "用三层同心圆理清核心概念关系", "estimatedTime": "30分钟", "completed": True},
                    {"id": "s2", "title": "数据是如何喂给模型学习的", "description": "理解训练集、验证集与测试集分工", "estimatedTime": "35分钟", "completed": True},
                ],
            },
            {
                "title": "Python 编程与入门实战（循序渐进）",
                "description": "从变量循环到第一个分类小案例",
                "status": "active",
                "progress": 33.3,
                "days_ago": 3,
                "steps": [
                    {"id": "s1", "title": "Python 变量、列表与字典入门", "description": "通过生活清单类比掌握核心数据结构", "estimatedTime": "40分钟", "completed": True},
                    {"id": "s2", "title": "条件判断与循环练习", "description": "完成 5 道基础小练习建立编码手感", "estimatedTime": "45分钟", "completed": False},
                    {"id": "s3", "title": "用 Scikit-learn 跑通鸢尾花分类", "description": "体验训练-预测-评估完整闭环", "estimatedTime": "50分钟", "completed": False},
                ],
            },
        ],
        "records": [
            {"course_id": "ai-basics", "lesson_id": "ai-1", "title": "人工智能概述", "course_name": "AI 基础", "duration": 1400, "days_ago": 1},
            {"course_id": "python-basics", "lesson_id": "py-1", "title": "Python 基础语法入门", "course_name": "Python 基础", "duration": 1600, "days_ago": 2},
            {"course_id": "ai-basics", "lesson_id": "ai-2", "title": "机器学习核心直觉", "course_name": "AI 基础", "duration": 900, "days_ago": 4},
        ],
        "resources": [
            {
                "resource_type": "document",
                "title": "什么是过拟合（零基础类比降维版）",
                "difficulty": "easy",
                "chapter": "AI 基础",
                "content": "## 什么是过拟合？（通俗版）\n\n### 生活类比\n就像考前只死记硬背往年真题答案，原题全对，但一换数字和问法就不会做——**把训练数据里的噪声也当规律背下来了**。\n\n### 常见改善方法\n1. 增加训练样本量\n2. 简化模型复杂度\n3. 用测试集检验真实泛化能力\n\n> 参考来源：课程知识库 / 泛化与过拟合",
                "extra_data": {
                    "topic": "过拟合",
                    "difficulty": "easy",
                    "adapt_mode": "degrade",
                    "kb_sources": ["ai_intro / 过拟合与欠拟合"],
                    "review": {"status": "pass", "reasons": [], "evidence": ["ai_intro / 过拟合与欠拟合"]},
                    "debate": {"summary": "未发现事实冲突", "challenges": []},
                    "pipeline": [
                        {"agent": "resource", "action": "generate", "status": "success", "summary": "生成学习文档：过拟合（降维版）"},
                        {"agent": "challenge", "action": "critique", "status": "none", "summary": "质疑 0 条：未发现事实冲突"},
                        {"agent": "review", "action": "verify", "status": "pass", "summary": "pass："},
                    ],
                },
            }
        ],
    },
    {
        "username": "cyc",
        "password": "123",
        "major": "软件工程（在职硕士）",
        "grade": "研二",
        "summary": "在职硕士转岗实操型：工程经验丰富但碎片时间有限，偏好结果导向的实操手册与业务场景案例。",
        "dimensions": [
            ("knowledge_level", "中级（工程背景转岗）", 0.87, "后端工程经验丰富，正在补齐模型评估与部署能力"),
            ("cognitive_style", "问题驱动 + 案例迁移", 0.90, "喜欢先看业务目标与报错排查再回溯原理"),
            ("learning_preference", "五段式实操指南与代码案例", 0.91, "偏爱可直接复制验证的 lab_guide 步骤"),
            ("error_patterns", "关注上线指标但偶忽略数学前提假设", 0.74, "测评中理论推导题略弱于工程题"),
            ("learning_pace", "晚间碎片高效（每周 6-8h）", 0.84, "偏好 30-45 分钟闭环模块"),
            ("interest_areas", "NLP 应用、推荐与搜索、模型工程化", 0.89, "聚焦业务可落地的检索与推荐方案"),
            ("strength_weakness", "强项：系统设计与工程实现；弱项：概率统计推导", 0.85, "搜索推荐得分高，底层数学略弱"),
            ("motivation_type", "转岗晋升与工作提效", 0.92, "希望半年内完成部门 AI 应用试点"),
        ],
        "exams": [
            {
                "id": "seed_cyc_exam_1",
                "days_ago": 15,
                "difficulty": "medium",
                "courses": ["ai-basics", "recommend-search"],
                "total_questions": 10,
                "correct_count": 6,
                "exam_score": 60.0,
                "posture_score": 80.0,
                "composite_score": 66.0,
                "dimension_scores": {
                    "AI 基础": {"correct": 3, "total": 5},
                    "推荐与搜索": {"correct": 3, "total": 5},
                },
            },
            {
                "id": "seed_cyc_exam_2",
                "days_ago": 8,
                "difficulty": "medium",
                "courses": ["machine-learning", "recommend-search"],
                "total_questions": 10,
                "correct_count": 7,
                "exam_score": 70.0,
                "posture_score": 85.0,
                "composite_score": 74.5,
                "dimension_scores": {
                    "机器学习": {"correct": 3, "total": 5},
                    "推荐与搜索": {"correct": 4, "total": 5},
                },
            },
            {
                "id": "seed_cyc_exam_3",
                "days_ago": 2,
                "difficulty": "hard",
                "courses": ["nlp", "recommend-search"],
                "total_questions": 10,
                "correct_count": 8,
                "exam_score": 80.0,
                "posture_score": 86.0,
                "composite_score": 81.8,
                "dimension_scores": {
                    "自然语言处理": {"correct": 4, "total": 5},
                    "推荐与搜索": {"correct": 4, "total": 5},
                },
            },
        ],
        "paths": [
            {
                "title": "搜索推荐业务入门速通",
                "description": "面向在职工程师的召回-排序-评估核心链路（已完成）",
                "status": "completed",
                "progress": 100.0,
                "days_ago": 14,
                "steps": [
                    {"id": "s1", "title": "倒排索引与 BM25 召回原理", "description": "掌握关键词精确召回工程实践", "estimatedTime": "40分钟", "completed": True},
                    {"id": "s2", "title": "CTR 预估与线上 AB 实验指标", "description": "对齐工程落地核心业务指标", "estimatedTime": "45分钟", "completed": True},
                ],
            },
            {
                "title": "企业知识库问答系统落地",
                "description": "从文档解析到线上评估指标监控",
                "status": "active",
                "progress": 50.0,
                "days_ago": 5,
                "steps": [
                    {"id": "s1", "title": "多格式讲义分块与元数据设计", "description": "保留章节层级面包屑路径", "estimatedTime": "45分钟", "completed": True},
                    {"id": "s2", "title": "评估集搭建与幻觉率置信上界测算", "description": "建立持续回归质检标准", "estimatedTime": "60分钟", "completed": False},
                ],
            },
        ],
        "records": [
            {"course_id": "recommend-search", "lesson_id": "rs-1", "title": "推荐系统基础架构", "course_name": "推荐与搜索", "duration": 1800, "days_ago": 1},
            {"course_id": "nlp", "lesson_id": "nlp-2", "title": "文本检索与向量表示", "course_name": "自然语言处理", "duration": 1650, "days_ago": 3},
            {"course_id": "machine-learning", "lesson_id": "ml-2", "title": "特征工程与评估指标", "course_name": "机器学习", "duration": 1200, "days_ago": 6},
        ],
        "resources": [
            {
                "resource_type": "lab_guide",
                "title": "企业文档检索评估集搭建实操指南",
                "difficulty": "medium",
                "chapter": "自然语言处理",
                "content": "# 实操指南：企业文档检索评估集搭建\n\n## 目标\n用 30 分钟构建最小可用召回评估集，量化 Top-3 命中率。\n\n## 环境准备\n- Python 3.11+\n- 已切分好的课程 Markdown 切片\n\n## 分步操作\n1. 按章节抽样准备 20 条真实业务问题与对应章节 ID。\n2. 运行检索脚本记录 Top-3 返回结果。\n3. 统计 Recall@3 与误召回原因。\n\n## 验证检查点\n- 每条样本都能输出标准来源路径与命中布尔值。\n\n## 常见报错排错\n- 编码乱码：统一使用 `encoding=\"utf-8\"` 读取。\n\n## 参考来源\n- 课程知识库 / 信息检索评估",
                "extra_data": {
                    "topic": "企业文档检索评估集搭建",
                    "difficulty": "medium",
                    "kb_sources": ["ai_intro / 模型评估方法"],
                    "review": {"status": "pass", "reasons": [], "evidence": ["ai_intro / 模型评估方法"]},
                    "debate": {
                        "summary": "发现 1 处风险提示建议补充",
                        "challenges": [
                            {
                                "risk": "low",
                                "quote": "抽样 20 条即可代表全部场景",
                                "issue": "建议注明小样本仅适合烟雾验证，正式上线需扩大置信样本量。",
                            }
                        ],
                    },
                    "pipeline": [
                        {"agent": "resource", "action": "generate", "status": "success", "summary": "生成实操指南：企业文档检索评估集搭建"},
                        {"agent": "challenge", "action": "critique", "status": "found", "summary": "质疑 1 条：发现 1 处风险提示建议补充"},
                        {"agent": "resource", "action": "rebut", "status": "success", "summary": "据 1 条质疑修正"},
                        {"agent": "review", "action": "verify", "status": "pass", "summary": "pass："},
                    ],
                },
            }
        ],
    },
]


async def seed_demo_learners():
    """幂等注入三类典型学习者（lmc / zxl / cyc）的画像、考试、路径与审核资源种子。

    仅在对应演示用户缺少某类记录时补齐，绝不覆盖或破坏用户后续新增的数据。
    """
    now = datetime.utcnow()
    async with async_session() as session:
        seeded_users = []
        for spec in _DEMO_LEARNERS:
            res = await session.execute(select(User).where(User.username == spec["username"]))
            user = res.scalar_one_or_none()
            if not user:
                user = User(
                    username=spec["username"],
                    hashed_password=hash_password(spec["password"]),
                    major=spec["major"],
                    grade=spec["grade"],
                )
                session.add(user)
                await session.flush()
                await session.refresh(user)
            else:
                if not user.major:
                    user.major = spec["major"]
                if not user.grade:
                    user.grade = spec["grade"]

            # 1) 8 维画像（仅当无画像或无维度时注入）
            prof_res = await session.execute(
                select(StudentProfile).where(StudentProfile.user_id == user.id)
            )
            profile = prof_res.scalar_one_or_none()
            if not profile:
                profile = StudentProfile(user_id=user.id, summary=spec["summary"])
                session.add(profile)
                await session.flush()
                await session.refresh(profile)
            dim_count = await session.scalar(
                select(func.count()).select_from(ProfileDimension).where(ProfileDimension.profile_id == profile.id)
            )
            if not dim_count:
                if not profile.summary:
                    profile.summary = spec["summary"]
                for dim_type, val, conf, evidence in spec["dimensions"]:
                    session.add(ProfileDimension(
                        profile_id=profile.id,
                        dimension_type=dim_type,
                        value=val,
                        confidence=conf,
                        evidence=evidence,
                    ))

            # 2) 递进考试记录（仅当该用户无考试记录时注入）
            exam_count = await session.scalar(
                select(func.count()).select_from(ExamRecord).where(ExamRecord.user_id == user.id)
            )
            if not exam_count:
                for ex in spec["exams"]:
                    existing_ex = await session.scalar(
                        select(ExamRecord.id).where(ExamRecord.id == ex["id"])
                    )
                    if existing_ex:
                        continue
                    session.add(ExamRecord(
                        id=ex["id"],
                        user_id=user.id,
                        timestamp=now - timedelta(days=ex["days_ago"]),
                        difficulty=ex["difficulty"],
                        courses=ex["courses"],
                        total_questions=ex["total_questions"],
                        correct_count=ex["correct_count"],
                        exam_score=ex["exam_score"],
                        posture_score=ex["posture_score"],
                        composite_score=ex["composite_score"],
                        dimension_scores=ex["dimension_scores"],
                    ))

            # 3) 学习路径（含 completed + active，仅当该用户无路径时注入）
            path_count = await session.scalar(
                select(func.count()).select_from(LearningPath).where(LearningPath.user_id == user.id)
            )
            if not path_count:
                for lp in spec["paths"]:
                    created_dt = now - timedelta(days=lp["days_ago"])
                    session.add(LearningPath(
                        user_id=user.id,
                        title=lp["title"],
                        description=lp["description"],
                        steps=lp["steps"],
                        progress=lp["progress"],
                        status=lp["status"],
                        created_at=created_dt,
                        updated_at=created_dt,
                    ))

            # 4) 学习记录（仅当该用户无学习记录时注入）
            rec_count = await session.scalar(
                select(func.count()).select_from(LearningRecord).where(LearningRecord.user_id == user.id)
            )
            if not rec_count:
                for rec in spec["records"]:
                    session.add(LearningRecord(
                        user_id=user.id,
                        action="lesson_view",
                        resource_type="lesson",
                        duration=rec["duration"],
                        details={
                            "course_id": rec["course_id"],
                            "lesson_id": rec["lesson_id"],
                            "title": rec["title"],
                            "course_name": rec["course_name"],
                        },
                        created_at=now - timedelta(days=rec["days_ago"]),
                    ))
                for ex in spec["exams"]:
                    session.add(LearningRecord(
                        user_id=user.id,
                        action="exam_completed",
                        resource_type="exam",
                        duration=420,
                        details={
                            "difficulty": ex["difficulty"],
                            "courses": ex["courses"],
                            "exam_score": ex["exam_score"],
                            "composite_score": ex["composite_score"],
                        },
                        created_at=now - timedelta(days=ex["days_ago"]),
                    ))

            # 5) 带审核元数据的资源样本（仅当该用户无资源时注入）
            res_count = await session.scalar(
                select(func.count()).select_from(LearningResource).where(LearningResource.user_id == user.id)
            )
            if not res_count:
                for r in spec["resources"]:
                    session.add(LearningResource(
                        user_id=user.id,
                        resource_type=r["resource_type"],
                        title=r["title"],
                        content=r["content"],
                        difficulty=r["difficulty"],
                        chapter=r["chapter"],
                        extra_data=r["extra_data"],
                    ))

            seeded_users.append(spec["username"])

        await session.commit()
    print(f"[OK] 典型学习者演示种子已就绪: {', '.join(seeded_users)}")


INDUSTRIAL_IOT_QUESTIONS = [
    {"id": "iiot-c1", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "工业协议", "type": "choice", "difficulty": "easy", "question": "以下哪种工业协议原生内置 X.509 证书双向认证与信息模型地址空间？", "options": ["Modbus RTU", "Modbus TCP", "OPC UA", "RS-485"], "answer": 2},
    {"id": "iiot-c2", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "工业协议", "type": "choice", "difficulty": "medium", "question": "边缘网关通过 MQTT 上报关键告警事件时，为确保至少送达一次通常选择哪种 QoS？", "options": ["QoS 0", "QoS 1", "QoS -1", "广播模式"], "answer": 1},
    {"id": "iiot-c3", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "工业协议", "type": "choice", "difficulty": "easy", "question": "监测最高关注频率为 4kHz 的轴承振动信号时，工程推荐采样率应满足什么要求？", "options": ["低于 2kHz", "等于 4kHz", "高于 8kHz（工程常取 10.24kHz 以上）", "100Hz 即可"], "answer": 2},
    {"id": "iiot-t1", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "工业协议", "type": "truefalse", "difficulty": "medium", "question": "工业边缘 AI 采集网关默认应具备向 PLC 直接下发启停写指令的权限。", "answer": False},
    {"id": "iiot-s1", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "工业协议", "type": "shortanswer", "difficulty": "hard", "question": "请简述工业边缘网关实现断网续传与幂等写入的关键机制。", "keywords": ["环形缓冲", "WAL", "SQLite", "PUBACK", "唯一键", "device_id", "timestamp"], "sample_answer": "通过本地环形缓冲（SQLite/WAL）缓存未收到 PUBACK 的数据并设磁盘水位上限；以 (device_id, metric_name, timestamp_ns) 为联合唯一键写入时序库实现幂等去重，保留高优先级告警。"},

    {"id": "iiot-c4", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "振动特征", "type": "choice", "difficulty": "easy", "question": "高斯正态分布信号的峭度（Kurtosis）理论值约为多少？", "options": ["0", "1", "3", "10"], "answer": 2},
    {"id": "iiot-c5", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "振动特征", "type": "choice", "difficulty": "medium", "question": "滚动轴承早期微点蚀冲击刚出现时，哪一项时域指标往往最先明显升高？", "options": ["均值", "峭度/峰值因子", "采样周期", "数据行数"], "answer": 1},
    {"id": "iiot-c6", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "振动特征", "type": "choice", "difficulty": "hard", "question": "对振动信号提取微弱轴承冲击故障频率（BPFO/BPFI）最常用的解调方法是？", "options": ["均值滤波", "带通滤波 + 希尔伯特变换包络解调", "直接删除高频", "仅做直流偏置"], "answer": 1},
    {"id": "iiot-t2", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "振动特征", "type": "truefalse", "difficulty": "hard", "question": "使用重叠滑窗切片后的振动数据可以直接用随机 train_test_split 划分训练集和测试集。", "answer": False},
    {"id": "iiot-s2", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "振动特征", "type": "shortanswer", "difficulty": "hard", "question": "说明为什么 FFT 分析前常需加汉宁窗，以及多工况设备应如何进行特征归一化。", "keywords": ["频谱泄漏", "汉宁窗", "负载", "转速", "分桶", "归一化"], "sample_answer": "非整周期截断会产生频谱泄漏，加汉宁窗可抑制旁瓣泄漏；多工况（不同转速/负载）下正常振动能量差异大，需按转速或负载分桶归一化避免升负荷误报。"},

    {"id": "iiot-c7", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "预测性维护", "type": "choice", "difficulty": "easy", "question": "当工厂故障标签极度稀缺时，通常优先采用哪种建模策略？", "options": ["放弃监测", "无监督异常检测（如孤立森林/自编码器）", "只用人工抄表", "随机森林多分类"], "answer": 1},
    {"id": "iiot-c8", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "预测性维护", "type": "choice", "difficulty": "medium", "question": "预测性维护中剩余使用寿命（RUL）预测通常更惧怕哪类误差？", "options": ["早报（低估 RUL）", "晚报（高估 RUL）", "单位换算", "小数点保留"], "answer": 1},
    {"id": "iiot-c9", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "预测性维护", "type": "choice", "difficulty": "hard", "question": "设备预警模型上线产线初期，最稳妥的灰度验证方式是什么？", "options": ["直接联动自动硬停机", "Shadow Mode 影子模式并行观察", "关闭所有传统报警", "删除历史数据"], "answer": 1},
    {"id": "iiot-t3", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "预测性维护", "type": "truefalse", "difficulty": "medium", "question": "预警（Warning）级别告警可联动 CMMS 创建排查工单，而紧急停机仍需人工复核与安全联锁。", "answer": True},
    {"id": "iiot-s3", "course_id": "industrial-iot", "course_name": "工业互联网与预测性维护", "dimension": "预测性维护", "type": "shortanswer", "difficulty": "hard", "question": "简述预测性维护告警分级（黄/橙/红）与运维反馈回流闭环的设计要点。", "keywords": ["注意", "预警", "紧急", "CMMS", "工单", "影子模式", "漂移"], "sample_answer": "黄色注意纳入例行点检，橙色预警联动 CMMS 创建排查工单核查备件，红色紧急须工程师复核后人工降载停机；每次检修后回填真实故障模式并监控特征漂移（PSI/KS）。"},
]


async def seed_industrial_iot():
    """幂等注入跨学科示例课程「工业互联网与设备预测性维护实训」及 15 道配套考题。"""
    from pathlib import Path

    kb_dir = Path(__file__).resolve().parents[2] / "knowledge_base" / "industrial_iot"
    async with async_session() as session:
        course = await session.scalar(select(Course).where(Course.id == "industrial-iot"))
        if not course:
            session.add(Course(
                id="industrial-iot",
                title="工业互联网与设备预测性维护实训",
                description="跨学科工程实训课程：工业数据采集协议、振动分析与故障特征工程、预测性维护建模与运维闭环。",
            ))
            await session.flush()

        lessons_meta = [
            ("iiot-ch1", "工业数据采集与边缘协议", "chapter_1.md", "30分钟", "入门", "文档", 0),
            ("iiot-ch2", "设备振动分析与故障特征工程", "chapter_2.md", "40分钟", "中级", "文档", 1),
            ("iiot-ch3", "预测性维护建模与运维闭环", "chapter_3.md", "45分钟", "高级", "文档", 2),
        ]
        for lid, title, fname, duration, level, ltype, sort_order in lessons_meta:
            existing_lesson = await session.scalar(select(CourseLesson).where(CourseLesson.id == lid))
            if not existing_lesson:
                fpath = kb_dir / "chapters" / fname
                content = fpath.read_text(encoding="utf-8") if fpath.exists() else f"# {title}"
                session.add(CourseLesson(
                    id=lid,
                    course_id="industrial-iot",
                    title=title,
                    description=f"《工业互联网与设备预测性维护实训》{title}",
                    source="智学星球内置工程知识库",
                    duration=duration,
                    level=level,
                    type=ltype,
                    content=content,
                    sort_order=sort_order,
                ))

        added_q = 0
        for q in INDUSTRIAL_IOT_QUESTIONS:
            exists = await session.scalar(select(ExamQuestion).where(ExamQuestion.id == q["id"]))
            if not exists:
                session.add(ExamQuestion(**q))
                added_q += 1

        await session.commit()
    print(f"[OK] 工业互联网跨学科课程与考题种子已就绪 (新增考题: {added_q})")
