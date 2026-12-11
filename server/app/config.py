"""运行配置：数据目录、模型通道、鉴权密钥。

模型通道沿用 dfrog 的「按功能配模型 + Key」思路，但保持单文件、可覆盖：
- 环境变量 BIZDESK_MODEL_FILE 指向 json 可覆盖默认配置
- Key 支持两种模式：env（填环境变量名）/ direct（直接填 Key）
"""

import json
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    APP_DIR = Path(os.environ.get("APPDATA", Path(sys.executable).parent)) / "bizdesk"
else:
    APP_DIR = Path(__file__).resolve().parent.parent / "data"

APP_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = APP_DIR / "bizdesk.db"
MODEL_PATH = APP_DIR / "model_config.json"
UPLOAD_DIR = APP_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)

SECRET = os.environ.get("BIZDESK_SECRET") or "bizdesk-local-dev-secret"
TOKEN_TTL = 60 * 60 * 12

# 兜底：打包后没有 .env 也能用系统里的环境变量
DEFAULTS = {
    "chat":     {"model": "deepseek-chat",    "key_mode": "env", "key_value": "DEEPSEEK_API_KEY"},
    "nl2sql":   {"model": "deepseek-chat",    "key_mode": "env", "key_value": "DEEPSEEK_API_KEY"},
    "extract":  {"model": "deepseek-chat",    "key_mode": "env", "key_value": "DEEPSEEK_API_KEY"},
    "report":   {"model": "deepseek-chat",    "key_mode": "env", "key_value": "DEEPSEEK_API_KEY"},
    "vision":   {"model": "qwen3.8-max-0902", "key_mode": "env", "key_value": "DASHSCOPE_API_KEY"},
}

BASE_URLS = {
    "deepseek": "https://api.deepseek.com/v1",
    "dashscope": "https://dashscope.aliyuncs.com/compatible-mode/v1",
}


def _load() -> dict:
    cfg = {k: dict(v) for k, v in DEFAULTS.items()}
    for path in (MODEL_PATH, Path(os.environ.get("BIZDESK_MODEL_FILE", ""))):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                for k, v in data.items():
                    if isinstance(v, dict) and k in cfg:
                        cfg[k].update(v)
        except Exception:
            continue
    return cfg


def feature(feature: str) -> dict:
    cfg = _load().get(feature) or dict(DEFAULTS[feature])
    mode = cfg.get("key_mode", "env")
    key = cfg.get("key_value", "") if mode == "direct" else os.environ.get(cfg.get("key_value", ""), "")
    model = cfg.get("model", "")
    base = cfg.get("base_url") or BASE_URLS["dashscope" if "qwen" in model.lower() else "deepseek"]
    return {"model": model, "api_key": key, "base_url": base}


def save_model_config(data: dict) -> dict:
    """保存单项配置。direct 模式下 key_value 为空表示「保持原 Key 不变」。"""
    cfg = _load()
    for k, v in (data or {}).items():
        if k not in DEFAULTS or not isinstance(v, dict):
            continue
        cur = cfg[k]
        patch = {kk: vv for kk, vv in v.items() if kk in ("model", "key_mode", "base_url")}
        if v.get("key_mode") == "direct":
            if v.get("key_value"):
                patch["key_value"] = v["key_value"]
            elif cur.get("key_mode") != "direct":
                # 从 env 切到 direct 但没填 Key：清空，避免把变量名当成 Key 发出去
                patch["key_value"] = ""
        else:
            patch["key_value"] = v.get("key_value") or cur.get("key_value", "")
        cur.update(patch)
    MODEL_PATH.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    return cfg


def public_model_config() -> dict:
    """返回给前端：env 模式回显变量名（不敏感），direct 模式 Key 不回显（避免泄露到界面）"""
    out = {}
    for k, v in _load().items():
        f = feature(k)
        direct = v.get("key_mode") == "direct"
        out[k] = {
            "model": f["model"],
            "key_mode": v.get("key_mode", "env"),
            "key_value": "" if direct else v.get("key_value", ""),
            "base_url": f["base_url"],
            "key_ready": bool(f["api_key"]),
            "has_direct_key": bool(v.get("key_value")) if direct else False,
        }
    return out
