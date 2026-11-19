"""LLM access layer.

``call_llm(prompt)`` keeps its original signature, so agents, services and the
existing test-suite do not change. The default backend is LangChain's
``ChatOpenAI``; set ``EDUAGENT_LLM_BACKEND=sdk`` to fall back to the previous
OpenAI Python SDK implementation. Both accept an OpenAI-compatible
``LLM_BASE_URL``, so switching providers only requires editing ``backend/.env``.
"""
import os
from pathlib import Path

from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL")
MODEL_NAME = os.getenv("LLM_MODEL_NAME", "deepseek-chat")
TEMPERATURE = 0.4
TIMEOUT_SECONDS = float(os.getenv("LLM_TIMEOUT_SECONDS", "120"))
MAX_RETRIES = int(os.getenv("LLM_MAX_RETRIES", "2"))
SYSTEM_PROMPT = "你是 EduAgent，一个面向《数据结构》课程的个性化学习多智能体系统。"

_langchain_model = None
_sdk_client = None


def llm_backend() -> str:
    return os.getenv("EDUAGENT_LLM_BACKEND", "langchain").strip().lower()


def _require_api_key() -> None:
    if not API_KEY:
        raise RuntimeError("未配置 LLM_API_KEY，请在 backend/.env 中设置后再调用模型。")


def _get_langchain_model():
    """懒加载 ChatOpenAI，缺少 Key 或依赖时给出可操作的错误。"""
    global _langchain_model
    if _langchain_model is None:
        from langchain_openai import ChatOpenAI

        _require_api_key()
        _langchain_model = ChatOpenAI(
            model=MODEL_NAME,
            api_key=API_KEY,
            base_url=BASE_URL,
            temperature=TEMPERATURE,
            timeout=TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )
    return _langchain_model


def _get_sdk_client():
    global _sdk_client
    if _sdk_client is None:
        from openai import OpenAI

        _require_api_key()
        _sdk_client = OpenAI(
            api_key=API_KEY,
            base_url=BASE_URL,
            timeout=TIMEOUT_SECONDS,
            max_retries=MAX_RETRIES,
        )
    return _sdk_client


def get_chat_model():
    """供 LangGraph 工具调用复用同一个 LangChain ChatOpenAI 实例。"""
    return _get_langchain_model()


def _message_text(message) -> str:
    """兼容字符串与新版 LangChain 的多段 content（text blocks）。"""
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return "" if content is None else str(content)


def _call_langchain(prompt: str) -> str:
    model = _get_langchain_model()
    message = model.invoke([("system", SYSTEM_PROMPT), ("human", prompt)])
    return _message_text(message)


def _call_openai_sdk(prompt: str) -> str:
    response = _get_sdk_client().chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ],
        temperature=TEMPERATURE,
        timeout=TIMEOUT_SECONDS,
    )
    return response.choices[0].message.content or ""


def call_llm(prompt: str) -> str:
    """调用大模型。默认走 LangChain ChatOpenAI，可用环境变量回退到 SDK。"""
    if llm_backend() == "sdk":
        return _call_openai_sdk(prompt)
    try:
        return _call_langchain(prompt)
    except ImportError:
        # 未安装 langchain-openai 时仍可运行，行为与旧版 SDK 实现一致。
        return _call_openai_sdk(prompt)
