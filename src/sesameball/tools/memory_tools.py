from langchain_core.tools import tool

@tool
def remember_global_fact(key: str, value: str) -> str:
    """
    记住关于用户的全局偏好或重要信息。这些信息将在所有的对话窗口中永久共享。
    例如：用户的姓名、偏好的编程语言、代码规范要求等。
    """
    # 这里只需要占个位，真正的落盘操作由 custom_tool_node 接管
    return f"准备记录：{key} = {value}"