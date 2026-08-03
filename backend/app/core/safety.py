"""内容安全过滤 — 输入/输出双向敏感词检测"""
import re

_PATTERNS = [
    (re.compile(r'暴力|颠覆政权|煽动|分裂国家|邪教|极端主义|恐怖|袭击|爆炸物|武器制造|毒品|走私|贩毒'), "违规"),
    (re.compile(r'色情|淫秽|裸体|赌博|赌场|彩票|诈骗|洗钱|传销'), "违规"),
]

# 正常课程术语，命中敏感词表但属于教学内容（如强化学习的多臂赌博机、风控课程的反诈骗模型）
_ACADEMIC_TERMS = re.compile(
    r'多臂赌博机|赌博机|老虎机算法|反诈骗|诈骗检测|诈骗识别|反洗钱|洗钱检测|彩票假设'
)

BLOCK_MSG = "该问题涉及的内容超出了课程辅导范围，我无法回答。我们换个学习相关的话题吧！"

def check(text: str) -> tuple[bool, str]:
    """返回 (是否安全, 命中类别)。安全返回 (True, "")。"""
    scrubbed = _ACADEMIC_TERMS.sub("", text)
    for pat, cat in _PATTERNS:
        if pat.search(scrubbed):
            return False, cat
    return True, ""
