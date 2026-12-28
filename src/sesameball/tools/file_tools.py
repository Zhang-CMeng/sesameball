from langchain_core.tools import tool
import os
import subprocess

@tool
def list_directory(path: str = ".") -> str:
    """
    列出指定目录下的所有文件和文件夹。如果不传 path 参数，默认列出当前目录。
    """
    try:
        base_path = os.path.abspath(".")
        target_path = os.path.abspath(path)
        
        if not target_path.startswith(base_path):
            return "错误：不能访问工作区以外的目录！"
            
        items = os.listdir(target_path)
        return "\n".join(items) if items else "目录是空的。"
    except Exception as e:
        return f"读取目录失败: {str(e)}"

@tool
def read_file(filepath: str) -> str:
    """
    读取指定文件的内容，并在每行前面加上行号。
    """
    try:
        base_path = os.path.abspath(".")
        target_path = os.path.abspath(filepath)
        if not target_path.startswith(base_path):
            return "错误：不能访问工作区以外的目录！"
            
        if not os.path.isfile(target_path):
            return f"错误：找不到文件 {filepath}"
            
        with open(target_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
            
        output = []
        for i, line in enumerate(lines[:500], 1):
            output.append(f"{i:4d} | {line.rstrip()}")
            
        if len(lines) > 500:
            output.append("... (文件过长，已截断，仅显示前 500 行)")
            
        return "\n".join(output)
    except Exception as e:
        return f"读取文件失败: {str(e)}"

@tool
def write_file(filepath: str, content: str) -> str:
    """
    将内容写入到指定的文件中。如果文件不存在则创建，存在则覆盖。
    """
    try:
        base_path = os.path.abspath(".")
        target_path = os.path.abspath(filepath)
        if not target_path.startswith(base_path):
            return "错误：不能在工作区以外的目录创建文件！"
            
        # 确保目录存在（安全过滤空字符串）
        dir_name = os.path.dirname(target_path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)
            
        with open(target_path, "w", encoding="utf-8") as f:
            f.write(content)
            
        return f"成功：文件已成功写入到 {filepath}"
    except Exception as e:
        return f"写入文件失败: {str(e)}"

@tool
def run_command(command: str) -> str:
    """
    在当前工作区执行终端命令（如 python xxx.py, pytest 等），并返回标准输出和错误输出。
    """
    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=os.path.abspath("."),  # 强制在项目根目录执行
            capture_output=True,
            text=True,
            timeout=30  # 限制 30 秒超时
        )
        
        output = []
        if result.stdout:
            output.append(f"--- 标准输出 ---\n{result.stdout}")
        if result.stderr:
            output.append(f"--- 错误输出 ---\n{result.stderr}")
            
        if not output:
            return "命令执行成功，没有输出。"
            
        return "\n".join(output)
        
    except subprocess.TimeoutExpired:
        return "错误：命令执行超时（超过 30 秒），已被强制终止。"
    except Exception as e:
        return f"命令执行异常: {str(e)}"