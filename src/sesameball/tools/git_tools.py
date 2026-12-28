from langchain_core.tools import tool
import subprocess

@tool
def git_status() -> str:
    """查看当前 Git 仓库的状态（有哪些文件被修改了）。"""
    try:
        result = subprocess.run("git status", shell=True, capture_output=True, text=True, timeout=10)
        return result.stdout if result.stdout else "没有文件被修改。"
    except Exception as e:
        return f"获取 Git 状态失败: {str(e)}"

@tool
def git_diff(filepath: str = "") -> str:
    """查看当前代码的差异（改动详情）。"""
    try:
        cmd = f"git diff {filepath}" if filepath else "git diff"
        result = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
        output = result.stdout
        # 限制输出长度，防止撑爆 Token
        if len(output) > 3000:
            output = output[:3000] + "\n\n... (差异过长，已截断)"
        return output if output else "没有未提交的差异。"
    except Exception as e:
        return f"获取 Git 差异失败: {str(e)}"

@tool
def git_commit(message: str) -> str:
    """将当前所有改动提交到 Git，并附带 commit 信息。"""
    try:
        subprocess.run("git add .", shell=True, capture_output=True, text=True, timeout=10)
        result = subprocess.run(f'git commit -m "{message}"', shell=True, capture_output=True, text=True, timeout=10)
        if result.returncode == 0:
            return f"提交成功：{message}"
        else:
            return f"提交失败：{result.stderr}"
    except Exception as e:
        return f"Git 提交异常: {str(e)}"