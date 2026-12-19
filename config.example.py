"""
配置模板：复制本文件为 config.py，然后填入你自己的 API Key。
    copy config.example.py config.py
也可以不填在文件里，改为设置同名系统环境变量（环境变量优先）。
"""
import os

MODELS = {
    "glm-4": {
        "base_url": "https://open.bigmodel.cn/api/paas/v4",
        "api_key": os.getenv("ZHIPU_API_KEY", "在此填入智谱APIKey"),
        "model": "glm-4-plus",
        "strengths": ["统筹规划", "中文写作", "通用推理"],
    },
    "deepseek": {
        "base_url": "https://api.deepseek.com/v1",
        "api_key": os.getenv("DEEPSEEK_API_KEY", "在此填入DeepSeek APIKey"),
        "model": "deepseek-chat",
        "strengths": ["代码", "逻辑推理"],
    },
    "qwen": {
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "api_key": os.getenv("DASHSCOPE_API_KEY", "在此填入阿里云百炼APIKey"),
        "model": "qwen-plus",
        "strengths": ["数学", "中文写作"],
    },
    "kimi": {
        "base_url": "https://api.moonshot.cn/v1",
        "api_key": os.getenv("MOONSHOT_API_KEY", "在此填入Moonshot APIKey"),
        "model": "moonshot-v1-32k",
        "strengths": ["长文本阅读", "资料整理"],
    },
}

# 统筹规划用哪个模型（建议用能力最强的）
PLANNER_MODEL = "glm-4"

# 审查员轮换顺序（审查时会自动避开原作者，换人审查）
REVIEWER_ORDER = ["deepseek", "qwen", "glm-4", "kimi"]
