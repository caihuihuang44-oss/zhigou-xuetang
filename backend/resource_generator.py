import re
import uuid
from pathlib import Path
from typing import Any, Dict, List

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN
from pptx.util import Inches, Pt


OUTPUT_DIR = Path(__file__).resolve().parent / "generated"
PPT_DIR = OUTPUT_DIR / "ppt"
ANIMATION_DIR = OUTPUT_DIR / "animations"


def ensure_output_dirs() -> None:
    PPT_DIR.mkdir(parents=True, exist_ok=True)
    ANIMATION_DIR.mkdir(parents=True, exist_ok=True)


def _plain(value: Any, fallback: str = "") -> str:
    if isinstance(value, list):
        return "、".join(str(item) for item in value if item)
    if value is None:
        return fallback
    return str(value).strip() or fallback


def _markdown_sections(markdown: str) -> List[Dict[str, Any]]:
    sections: List[Dict[str, Any]] = []
    current = {"title": "学习路径", "bullets": []}
    for raw_line in str(markdown or "").splitlines():
        line = raw_line.strip()
        if not line or re.fullmatch(r"[-|: ]+", line):
            continue
        heading = re.match(r"^#{1,4}\s+(.+)$", line)
        if heading:
            if current["bullets"]:
                sections.append(current)
            current = {"title": heading.group(1), "bullets": []}
            continue
        if line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if cells and not all(re.fullmatch(r":?-+:?", cell) for cell in cells):
                current["bullets"].append(" · ".join(cells))
            continue
        line = re.sub(r"^(?:[-*]|\d+[.、])\s*", "", line)
        line = re.sub(r"[*_`]", "", line)
        if line:
            current["bullets"].append(line)
    if current["bullets"]:
        sections.append(current)
    return sections[:10]


def generate_ppt(student_id: str, profile: Dict[str, Any], plan: str) -> Path:
    ensure_output_dirs()
    output_path = PPT_DIR / f"eduagent_{student_id}_{uuid.uuid4().hex[:10]}.pptx"
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)

    title_slide = prs.slides.add_slide(prs.slide_layouts[0])
    title_slide.background.fill.solid()
    title_slide.background.fill.fore_color.rgb = RGBColor(241, 247, 243)
    title_slide.shapes.title.text = "数据结构个性化学习方案"
    title_slide.placeholders[1].text = (
        f"学习目标：{_plain(profile.get('learning_goal'), '巩固数据结构核心知识')}\n"
        f"学习周期：{_plain(profile.get('time_arrangement'), '按学习进度调整')}"
    )

    for section in _markdown_sections(plan):
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = section["title"][:50]
        text_frame = slide.placeholders[1].text_frame
        text_frame.clear()
        for index, bullet in enumerate(section["bullets"][:7]):
            paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
            paragraph.text = bullet[:180]
            paragraph.font.size = Pt(20)
            paragraph.space_after = Pt(10)

    summary = prs.slides.add_slide(prs.slide_layouts[1])
    summary.shapes.title.text = "学习建议"
    frame = summary.placeholders[1].text_frame
    suggestions = [
        f"优先突破：{_plain(profile.get('weak_points'), '当前薄弱知识点')}",
        f"资源偏好：{_plain(profile.get('resource_preference'), '讲解、代码与练习结合')}",
        "每完成一次练习，根据错题更新学习画像和下一步路径。",
    ]
    for index, text in enumerate(suggestions):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.text = text
        paragraph.font.size = Pt(22)

    for slide in prs.slides:
        if slide.shapes.title:
            for paragraph in slide.shapes.title.text_frame.paragraphs:
                paragraph.font.name = "Microsoft YaHei"
                paragraph.font.color.rgb = RGBColor(42, 83, 72)
                paragraph.font.size = Pt(28)
                paragraph.alignment = PP_ALIGN.LEFT

    prs.save(output_path)
    return output_path


def _font(size: int):
    candidates = [
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
    ]
    for path in candidates:
        if path.exists():
            return ImageFont.truetype(str(path), size)
    return ImageFont.load_default()


def generate_animation(student_id: str, profile: Dict[str, Any], diagnosis: Any, topic=None) -> Path:
    from .animation_trace import animation_trace, recommended_topic
    import math
    trace = animation_trace(topic or recommended_topic(profile, diagnosis))
    ensure_output_dirs()
    output_path = ANIMATION_DIR / f"eduagent_{student_id}_{uuid.uuid4().hex[:10]}.gif"
    frames = []
    title_font, node_font, body_font = _font(28), _font(20), _font(18)
    for index, step in enumerate(trace['steps']):
        image = Image.new('RGB', (960, 680), '#f6faf7')
        draw = ImageDraw.Draw(image)
        draw.text((25, 15), trace['title'], fill='#285449', font=title_font)
        draw.text((25, 55), f"第 {index+1} / {len(trace['steps'])} 步", fill='#285449', font=body_font)
        nodes = {node['id']: node for node in step['nodes']}
        for a, b in step['edges']:
            left, right = nodes[a], nodes[b]
            dx, dy = right['x']-left['x'], right['y']-left['y']
            distance = math.hypot(dx, dy)
            ux, uy = dx/distance, dy/distance
            gap = 49 if trace['topic'].startswith('list-') else 30
            x1, y1 = left['x']+ux*gap, left['y']+uy*gap+90
            x2, y2 = right['x']-ux*gap, right['y']-uy*gap+90
            draw.line((x1,y1,x2,y2), fill='#64867b', width=3)
            if trace['topic'].startswith('list-'):
                draw.polygon([(x2,y2),(x2-ux*13-uy*6,y2-uy*13+ux*6),
                              (x2-ux*13+uy*6,y2-uy*13-ux*6)], fill='#64867b')
        for node in step['nodes']:
            x, y = node['x'], node['y']+90
            fill = '#f8d774' if node['id'] in step['active'] else '#e5eee9'
            if node.get('height'):
                draw.rounded_rectangle((x-38,y-node['height'],x+38,y), radius=7, fill=fill, outline='#64867b', width=2)
                draw.text((x,y+15), node['label'], anchor='mm', fill='#234b3c', font=node_font)
            else:
                draw.rounded_rectangle((x-45,y-25,x+45,y+25), radius=14, fill=fill, outline='#64867b', width=2)
                draw.text((x,y), node['label'], anchor='mm', fill='#234b3c', font=node_font)
        draw.text((25, 460), step['text'], fill='#234b3c', font=body_font)
        draw.text((25, 505), '当前操作：' + trace['code'][step['line']], fill='#785b10', font=body_font)
        draw.text((25, 550), '输出：' + (' → '.join(step['output']) or '尚未输出'), fill='#234b3c', font=body_font)
        if trace['topic'].startswith('tree-'):
            draw.text((25, 595), '调用栈（底 → 顶）：' + (' → '.join(step['stack']) or '空'), fill='#234b3c', font=body_font)
        frames.append(image)
    frames[0].save(output_path, save_all=True, append_images=frames[1:], duration=1500, loop=0, optimize=True)
    return output_path
