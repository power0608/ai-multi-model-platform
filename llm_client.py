import json
import urllib.request

from config import MODELS


def chat(model_key, messages, temperature=0.7, timeout=180):
    """调用指定的大模型。messages 格式与 OpenAI 兼容接口一致"""
    cfg = MODELS[model_key]
    if "在此填入" in cfg["api_key"]:
        raise RuntimeError(f"请先在 config.py 中为 {model_key} 填入 API Key，或设置对应的环境变量")
    url = cfg["base_url"].rstrip("/") + "/chat/completions"
    body = json.dumps({
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    last_err = None
    for _ in range(2):  # 简单重试 2 次，防止网络抖动
        try:
            req = urllib.request.Request(url, data=body, headers=headers, method="POST")
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            return data["choices"][0]["message"]["content"]
        except Exception as e:
            last_err = e
    raise RuntimeError(f"调用模型 {model_key} 失败: {last_err}")
