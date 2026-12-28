from typing import TypedDict, Annotated, List
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage

class SesameballState(TypedDict):
    # 共享字段
    messages: Annotated[list[AnyMessage], add_messages]
    
    # 控制流与任务状态
    task_queue: List[str]
    current_step: str
    retry_count: int
    
    # UI 开关：是否允许使用网络搜索
    enable_search: bool