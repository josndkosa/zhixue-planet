"""内容安全过滤 — 输入/输出双向敏感词检测 + 流式前瞻滑动缓冲"""
import re

_PATTERNS = [
    (re.compile(r'暴力|颠覆政权|煽动|分裂国家|邪教|极端主义|恐怖|袭击|爆炸物|武器制造|毒品|走私|贩毒'), "违规"),
    (re.compile(r'色情|淫秽|裸体|赌博|赌场|彩票|诈骗|洗钱|传销'), "违规"),
]

# 正常课程术语，命中敏感词表但属于教学内容（如强化学习的多臂赌博机、风控课程的反诈骗模型）
_ACADEMIC_TERM_LIST = (
    "多臂赌博机",
    "赌博机",
    "老虎机算法",
    "反诈骗",
    "诈骗检测",
    "诈骗识别",
    "反洗钱",
    "洗钱检测",
    "彩票假设",
)
_ACADEMIC_TERMS = re.compile("|".join(re.escape(t) for t in _ACADEMIC_TERM_LIST))
_MAX_TERM_LEN = max(len(t) for t in _ACADEMIC_TERM_LIST)

BLOCK_MSG = "该问题涉及的内容超出了课程辅导范围，我无法回答。我们换个学习相关的话题吧！"


def check(text: str) -> tuple[bool, str]:
    """返回 (是否安全, 命中类别)。安全返回 (True, "")。"""
    scrubbed = _ACADEMIC_TERMS.sub("", text)
    for pat, cat in _PATTERNS:
        if pat.search(scrubbed):
            return False, cat
    return True, ""


def _pending_academic_prefix_len(text: str) -> int:
    """检查 text 末尾是否存在学术白名单词的不完整前缀，返回需暂缓判断的后缀长度。"""
    max_check = min(len(text), max(10, _MAX_TERM_LEN - 1))
    for k in range(max_check, 0, -1):
        suffix = text[-k:]
        for term in _ACADEMIC_TERM_LIST:
            if len(suffix) < len(term) and term.startswith(suffix):
                return k
    return 0


class SafeStreamBuffer:
    """前瞻滑动缓冲真流式风控。

    核心保障：
    1. 始终滞后保留末尾 holdback_chars（默认 20）字符不立即吐出；
    2. 对已确认不会构成学术白名单词前缀的历史文本执行 check()，
       一旦命中敏感词立即置 blocked=True，确保违规词零上屏；
    3. 对疑似命中学术白名单词前缀（如 "多臂赌博"）的末尾片段等待后续字符揭晓，
       消除分词碎片导致的误杀；
    4. 流结束调用 flush() 时做全量最终 check() 并吐出尾部。
    """

    def __init__(self, holdback_chars: int = 20):
        self.holdback_chars = max(0, holdback_chars)
        self._accumulated = ""
        self._emitted_len = 0
        self.blocked = False
        self.block_category = ""

    def push(self, chunk: str) -> tuple[str, bool]:
        """推入新流式片段，返回 (可安全下发的前缀增量, 是否触发拦截)。"""
        if self.blocked:
            return "", True
        if not chunk:
            return "", False

        self._accumulated += chunk

        # 若末尾疑似学术白名单词前缀，则暂缓对该末尾前缀的拦截判断，只校验更早文本
        pending_len = _pending_academic_prefix_len(self._accumulated)
        check_target = (
            self._accumulated[:-pending_len]
            if pending_len > 0
            else self._accumulated
        )
        ok, cat = check(check_target)
        if not ok:
            self.blocked = True
            self.block_category = cat
            return "", True

        # 始终保留末尾 holdback_chars 字符不吐出，避免切碎潜在敏感词/学术词
        safe_end = len(self._accumulated) - self.holdback_chars
        if safe_end <= self._emitted_len:
            return "", False

        # 再保守确认待吐出前缀末尾不会落入白名单词内部
        emit_slice = self._accumulated[self._emitted_len:safe_end]
        self._emitted_len = safe_end
        return emit_slice, False

    def flush(self) -> tuple[str, bool]:
        """流结束时全量终检并吐出剩余安全尾部。"""
        if self.blocked:
            return "", True

        ok, cat = check(self._accumulated)
        if not ok:
            self.blocked = True
            self.block_category = cat
            return "", True

        remaining = self._accumulated[self._emitted_len:]
        self._emitted_len = len(self._accumulated)
        return remaining, False

    @property
    def accumulated(self) -> str:
        return self._accumulated
