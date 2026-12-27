"""应用配置"""
import secrets
import warnings
import os
from dotenv import load_dotenv

load_dotenv()

# DeepSeek 主力大模型配置
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")
DEEPSEEK_MODEL = os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
DEEPSEEK_API_URL = os.getenv("DEEPSEEK_API_URL", "https://api.deepseek.com/v1/chat/completions")

# Round 3：大小模型分层路由配置（留空则动态回退至主 DEEPSEEK_* 配置，零配置开箱即用）
LLM_MAIN_MODEL = os.getenv("LLM_MAIN_MODEL", "").strip()
LLM_MAIN_API_KEY = os.getenv("LLM_MAIN_API_KEY", "").strip()
LLM_MAIN_BASE_URL = os.getenv("LLM_MAIN_BASE_URL", "").strip()

LLM_FAST_MODEL = os.getenv("LLM_FAST_MODEL", "").strip()
LLM_FAST_API_KEY = os.getenv("LLM_FAST_API_KEY", "").strip()
LLM_FAST_BASE_URL = os.getenv("LLM_FAST_BASE_URL", "").strip()

# Round 4：Embedding 混合检索配置（可选；留空自动无感回退纯 2-gram BM25 检索）
EMBEDDING_API_KEY = os.getenv("EMBEDDING_API_KEY", "").strip()
EMBEDDING_BASE_URL = os.getenv("EMBEDDING_BASE_URL", "").strip()
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "").strip()
KB_RRF_K = int(os.getenv("KB_RRF_K", "60"))

# Round 7：后端禁网限额隔离容器代码沙箱配置
SANDBOX_MODE = os.getenv("SANDBOX_MODE", "docker_run").strip().lower()  # docker_run | container_exec
SANDBOX_DOCKER_BIN = os.getenv("SANDBOX_DOCKER_BIN", "docker").strip()
SANDBOX_IMAGE = os.getenv("SANDBOX_IMAGE", "zhixue-sandbox:latest").strip()
SANDBOX_CONTAINER_NAME = os.getenv("SANDBOX_CONTAINER_NAME", "").strip()
SANDBOX_TIMEOUT_SECONDS = int(os.getenv("SANDBOX_TIMEOUT_SECONDS", "5"))
SANDBOX_MEMORY_LIMIT = os.getenv("SANDBOX_MEMORY_LIMIT", "512m").strip()
SANDBOX_CPUS = os.getenv("SANDBOX_CPUS", "0.5").strip()
SANDBOX_PIDS_LIMIT = int(os.getenv("SANDBOX_PIDS_LIMIT", "32"))
SANDBOX_MAX_OUTPUT_BYTES = int(os.getenv("SANDBOX_MAX_OUTPUT_BYTES", "16384"))
SANDBOX_RATE_LIMIT_PER_MINUTE = int(os.getenv("SANDBOX_RATE_LIMIT_PER_MINUTE", "10"))

# 数据库配置
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./zhixue_planet.db")

# JWT配置
def resolve_secret_key(value: str | None) -> str:
    """Use a runtime-generated key when SECRET_KEY is not configured."""
    configured = (value or "").strip()
    if configured:
        return configured

    warnings.warn(
        "SECRET_KEY 未配置：已生成临时随机密钥，重启后旧登录会话将失效。"
        "请在 .env 中设置 SECRET_KEY。",
        UserWarning,
        stacklevel=2,
    )
    print(
        "[WARNING] SECRET_KEY 未配置：已生成临时随机密钥，"
        "重启后旧登录会话将失效。请在 .env 中设置 SECRET_KEY。"
    )
    return secrets.token_urlsafe(48)


SECRET_KEY = resolve_secret_key(os.getenv("SECRET_KEY"))
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7  # 7天

# 应用配置
APP_HOST = os.getenv("APP_HOST", "0.0.0.0")
APP_PORT = int(os.getenv("APP_PORT", "8000"))
DEBUG = os.getenv("DEBUG", "true").lower() == "true"

# 智能体配置
AGENT_CONFIG = {
    "profile_dimensions": [
        "knowledge_level",      # 知识基础：入门/中级/高级
        "cognitive_style",      # 认知风格：视觉型/听觉型/动觉型
        "learning_preference",  # 学习偏好：理论/实践/案例
        "error_patterns",       # 易错点分析
        "learning_pace",        # 学习节奏：快速/适中/慢速
        "interest_areas",       # 兴趣方向
        "strength_weakness",    # 优势与薄弱点
        "motivation_type"       # 动机类型
    ],
    "resource_types": [
        "document",         # 专业课程讲解文档
        "mind_map",         # 知识点思维导图
        "exercises",        # 练习题目
        "reading_material", # 拓展阅读材料
        "video_script",     # 多模态教学视频脚本
        "code_case",        # 代码类实操案例
        "html_animation"    # HTML5 教学动画
    ]
}
