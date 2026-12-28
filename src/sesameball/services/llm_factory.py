import os
import json
from langchain_deepseek import ChatDeepSeek
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage

CONFIG_FILE = "sesameball_config.json"

class PatchedChatDeepSeek(ChatDeepSeek):
    def _get_request_payload(self, input_, *, stop=None, **kwargs):
        payload = super()._get_request_payload(input_, stop=stop, **kwargs)
        original_messages = self._convert_input(input_).to_messages()
        ai_idx = 0
        for message in payload.get("messages", []):
            if message["role"] == "assistant":
                if isinstance(message.get("content"), list):
                    text_parts = [block.get("text", "") for block in message["content"] if isinstance(block, dict)]
                    message["content"] = "".join(text_parts) if text_parts else ""
                if ai_idx < len(original_messages):
                    original_msg = original_messages[ai_idx]
                    if isinstance(original_msg, AIMessage):
                        rc = original_msg.additional_kwargs.get("reasoning_content")
                        if rc is not None:
                            message["reasoning_content"] = rc
                    ai_idx += 1
        return payload

def load_config():
    """读取本地配置，如果没有则返回默认值"""
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {
        "provider": "deepseek",
        "model": "deepseek-chat",
        "api_key": os.getenv("DEEPSEEK_API_KEY", "") # 兜底读取环境变量
    }

class LLMFactory:
    @staticmethod
    def build_llm(**kwargs) -> BaseChatModel:
        config = load_config()
        provider = config.get("provider", "deepseek")
        model = config.get("model", "deepseek-chat")
        api_key = config.get("api_key", "")

        if provider == "deepseek":
            return PatchedChatDeepSeek(
                model=model, 
                api_key=api_key,
                **kwargs
            )
            
        # 【扩展点】如果以后接其他 OpenAI 兼容模型（如 Qwen, Kimi）
        elif provider == "openai_compatible":
            from langchain_openai import ChatOpenAI
            return ChatOpenAI(
                model=model,
                api_key=api_key,
                base_url=config.get("base_url", ""),
                **kwargs
            )
        
        # 兜底
        return PatchedChatDeepSeek(model="deepseek-chat", api_key=api_key, **kwargs)