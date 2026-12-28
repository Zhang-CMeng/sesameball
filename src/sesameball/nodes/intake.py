from sesameball.graph.state import SesameballState

def intake_node(state: SesameballState) -> dict:
    """
    intake 节点：接收用户输入，初始化任务状态。
    """
    print("--- [节点] intake 正在执行 ---")
    
    # 初始化任务队列
    return {
        "task_queue": ["任务已接收，等待 Planner 拆解"],
        "current_step": "intake_done",
        "retry_count": 0
    }