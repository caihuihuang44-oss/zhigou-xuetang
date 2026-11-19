"""Prompts used by the course-pack feature.

The core agents keep their original prompts untouched. Instead,
``apply_course_context`` prepends a course override block, which is enough for
the model to reinterpret "《数据结构》" as the uploaded course. Keeping it here
means ``backend/prompts.py`` stays exactly as it is.
"""
from typing import Any, Dict, Optional


PROFILE_PROMPT = """你是课程画像解析智能体。请阅读下面的教材节选，输出一门课程的结构化画像。

要求：
1. 只输出 JSON，不要输出 Markdown 代码围栏或解释文字。
2. 严格使用以下字段：
{{
  "course_name": "课程名称",
  "code_language": "主要编程语言，例如 C / Python；没有编程内容填 None",
  "summary": "80 字以内的课程概述",
  "chapters": [{{"title": "章节名", "knowledge_points": ["知识点1", "知识点2"]}}],
  "terminology": ["本课程最关键的术语或概念"],
  "question_mix": {{"choice": 3, "judge": 1, "blank": 1, "coding": 1}},
  "supports_animation": false,
  "supports_programming": true
}}
3. chapters 必须依据教材的真实目录或标题层级，按出现顺序输出，最多 20 章。
4. 每章的知识点必须来自教材内容，不要编造；无法判断时给空数组。
5. terminology 输出 10-30 个教材中高频且具有区分度的术语。
6. 如果教材是算法或数据结构类，supports_animation 填 true；纯理论课程填 false。
7. 如果课程包含可运行代码练习，supports_programming 填 true，并在 question_mix.coding 给出题量；否则填 false 且 coding 为 0。

教材名称：
{name}

教材节选：
{sample}
"""


def profile_prompt(name: str, sample: str) -> str:
    return PROFILE_PROMPT.format(name=name, sample=sample)


def course_context_block(profile: Optional[Dict[str, Any]]) -> str:
    """Build the override block that is prepended to the original prompts."""
    if not profile:
        return ''

    name = str(profile.get('course_name') or '当前课程').strip()
    language = str(profile.get('code_language') or 'C').strip()
    summary = str(profile.get('summary') or '').strip()

    chapters = []
    for item in (profile.get('chapters') or [])[:20]:
        title = str(item.get('title') or '').strip() if isinstance(item, dict) else str(item).strip()
        if title:
            chapters.append(title)
    terms = [str(term).strip() for term in (profile.get('terminology') or [])[:30] if str(term).strip()]
    mix = profile.get('question_mix') if isinstance(profile.get('question_mix'), dict) else {}

    lines = [
        '【课程设定（优先级高于下方提示词）】',
        f'- 当前课程：《{name}》'
        + (f'。课程概述：{summary}' if summary else ''),
        '- 下面提示词中出现的“《数据结构》”“数据结构课程”一律指当前课程《' + name + '》。',
        '- 所有例子、练习、代码案例和拓展阅读必须基于当前课程的章节与术语，不得生成课程之外的内容。',
    ]
    if chapters:
        lines.append('- 课程章节：' + '、'.join(chapters) + '。')
    if terms:
        lines.append('- 核心术语：' + '、'.join(terms) + '。')
    if language and language.lower() not in {'none', '无', ''}:
        lines.append(f'- 代码示例与编程题使用 {language} 语言。')
    if mix:
        parts = [f'{label}{mix[key]} 道' for key, label in
                 (('choice', '选择题'), ('judge', '判断题'), ('blank', '填空题'), ('coding', '编程题'))
                 if str(mix.get(key, 0)).isdigit() and int(mix.get(key, 0)) > 0]
        if parts:
            lines.append('- 练习题配比：' + '、'.join(parts) + '。')
    if not profile.get('supports_programming', True):
        lines.append('- 本课程不要求生成编程题：编程题数量为 0，代码案例改为课程相关的伪代码或示例。')
    if not profile.get('supports_animation', False):
        lines.append('- 本课程不需要算法动画，请用文字步骤或伪代码代替。')

    lines.append('【课程设定结束】')
    return '\n'.join(lines)


def apply_course_context(prompt: str, profile: Optional[Dict[str, Any]]) -> str:
    block = course_context_block(profile)
    if not block:
        return prompt
    return f'{block}\n\n{prompt}'
