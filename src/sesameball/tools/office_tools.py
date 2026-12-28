import os
from langchain_core.tools import tool
from pptx import Presentation
from pptx.util import Inches, Pt
from docx import Document

@tool
def create_presentation(filepath: str, title: str, slides_data: str) -> str:
    """
    生成一个 PPT 文件。你只需要提供大纲，Python 会自动排版。
    
    Args:
        filepath: 保存路径，例如 'test.pptx' 或 '/mnt/c/Users/你的用户名/Desktop/test.pptx'
        title: PPT 的主标题（第一页大标题）
        slides_data: 幻灯片内容，必须是一段 JSON 字符串，格式如下：
            [{"title": "第二页标题", "content": "第二页正文"}, {"title": "第三页标题", "content": "第三页正文"}]
    """
    try:
        # 解析大模型给的 JSON 数据
        import json
        slides = json.loads(slides_data)
        
        prs = Presentation()
        
        # 1. 创建封面
        title_slide_layout = prs.slide_layouts[0]
        slide = prs.slides.add_slide(title_slide_layout)
        slide.shapes.title.text = title
        slide.placeholders[1].text = "Sesameball 自动生成"
        
        # 2. 创建正文页
        bullet_slide_layout = prs.slide_layouts[1]
        for slide_info in slides:
            slide = prs.slides.add_slide(bullet_slide_layout)
            slide.shapes.title.text = slide_info.get("title", "")
            slide.placeholders[1].text = slide_info.get("content", "")
            
        # 确保目录存在
        target_path = os.path.abspath(filepath)
        dir_name = os.path.dirname(target_path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)
            
        prs.save(target_path)
        return f"成功：PPT 已生成并保存至 {filepath}"
    except Exception as e:
        return f"生成 PPT 失败: {str(e)}"

@tool
def create_word_document(filepath: str, title: str, content: str) -> str:
    """
    生成一个 Word 文档（.docx），自动排版。
    """
    try:
        doc = Document()
        doc.add_heading(title, 0)
        doc.add_paragraph(content)
        
        target_path = os.path.abspath(filepath)
        dir_name = os.path.dirname(target_path)
        if dir_name:
            os.makedirs(dir_name, exist_ok=True)
            
        doc.save(target_path)
        return f"成功：Word 文档已保存至 {filepath}"
    except Exception as e:
        return f"生成 Word 失败: {str(e)}"