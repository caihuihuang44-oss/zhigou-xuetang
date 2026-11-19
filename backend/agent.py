import json
import os
import re
from .llm import call_llm, llm_backend
from .knowledge import retrieve_knowledge
from .course_pack.prompts import apply_course_context
from .course_pack.retrieval import course_profile, retrieve_course_knowledge
from .prompts import (
    profile_prompt,
    diagnosis_prompt,
    planner_prompt,
    doc_prompt,
    mindmap_prompt,
    quiz_prompt,
    code_prompt,
    reading_prompt,
    verify_prompt,
    tutor_prompt
)
from concurrent.futures import ThreadPoolExecutor


MAX_PROFILE_CHARS = 800
MAX_DIAGNOSIS_CHARS = 900
MAX_CONTEXT_CHARS = 2200
MAX_VERIFY_SECTION_CHARS = 900
MAX_VERIFY_CONTEXT_CHARS = 1800
RAG_TOP_K = 2
# 上传教材（课程包）路径专用预算：教材体量远大于内置课程，需要更多上下文。
COURSE_RAG_TOP_K = 3
COURSE_MAX_CONTEXT_CHARS = 3000
COURSE_TUTOR_CONTEXT_CHARS = 3500
COURSE_CONTEXT_SCALE = 1.4
MAX_TUTOR_CONTEXT_CHARS = 2800
MAX_TUTOR_HISTORY_CHARS = 1200
MAX_TUTOR_QUIZ_CHARS = 900


def truncate_text(text: str, max_chars: int) -> str:
    if not text:
        return ""

    text = str(text).strip()
    if len(text) <= max_chars:
        return text

    return text[:max_chars] + "\n\n[content truncated to avoid token limit]"


def extract_json(text: str):
    """
    尝试从大模型返回内容中提取 JSON。
    有些模型会在 JSON 外面加说明，这里做兼容处理。
    """
    if not text:
        return {"raw": ""}

    text = text.strip()

    try:
        return json.loads(text)
    except Exception:
        pass

    match = re.search(r"\{[\s\S]*\}", text)

    if match:
        try:
            return json.loads(match.group())
        except Exception:
            return {"raw": text}

    return {"raw": text}


def build_rag_query(user_input: str, profile_raw: str = "", diagnosis_raw: str = "") -> str:
    """
    构建 RAG 检索查询文本。
    """
    return f"""
用户输入：
{user_input}

学习画像：
{profile_raw}

薄弱点诊断：
{diagnosis_raw}
"""


def to_prompt_text(value, max_chars: int = 1200) -> str:
    """
    将前端传来的画像、诊断、练习结果、历史对话等对象转成稳定的提示词文本。
    """
    if value is None:
        return "暂无"

    try:
        text = json.dumps(value, ensure_ascii=False, indent=2)
    except Exception:
        text = str(value)

    return truncate_text(text, max_chars)


def extract_diagnosis_items(diagnosis):
    """
    兼容不同诊断结构：{"diagnosis": [...]}, {"weak_points_analysis": [...]}, 或直接数组。
    """
    if isinstance(diagnosis, dict):
        if isinstance(diagnosis.get("diagnosis"), list):
            return diagnosis.get("diagnosis")
        if isinstance(diagnosis.get("weak_points_analysis"), list):
            return diagnosis.get("weak_points_analysis")

    if isinstance(diagnosis, list):
        return diagnosis

    return []


def deduplicate_diagnosis(diagnosis):
    """Remove repeated diagnosis cards while preserving the response structure."""
    items = extract_diagnosis_items(diagnosis)
    unique_items = []
    seen = set()

    for item in items:
        if isinstance(item, dict):
            knowledge_point = str(item.get("knowledge_point") or "").strip().casefold()
            if knowledge_point:
                key = ("knowledge_point", knowledge_point)
            else:
                key = (
                    "content",
                    str(item.get("problem") or "").strip().casefold(),
                    str(item.get("reason") or "").strip().casefold(),
                )
        else:
            key = ("text", str(item).strip().casefold())

        if key in seen:
            continue
        seen.add(key)
        unique_items.append(item)

    if isinstance(diagnosis, dict):
        normalized = dict(diagnosis)
        if isinstance(diagnosis.get("diagnosis"), list):
            normalized["diagnosis"] = unique_items
        elif isinstance(diagnosis.get("weak_points_analysis"), list):
            normalized["weak_points_analysis"] = unique_items
        return normalized

    return unique_items if isinstance(diagnosis, list) else diagnosis


def extract_related_points(diagnosis):
    points = []
    for item in extract_diagnosis_items(diagnosis):
        if isinstance(item, dict):
            value = item.get("knowledge_point") or item.get("problem")
        else:
            value = str(item)

        if value and value not in points:
            points.append(value)

    return points[:5]


def build_tutor_query(question: str, profile=None, diagnosis=None, quiz_summary=None) -> str:
    """
    构建智能辅导问答的 RAG 检索查询。
    """
    return f"""
学生问题：
{question}

学习画像：
{to_prompt_text(profile, MAX_PROFILE_CHARS)}

薄弱点诊断：
{to_prompt_text(diagnosis, MAX_DIAGNOSIS_CHARS)}

练习结果摘要：
{to_prompt_text(quiz_summary, MAX_TUTOR_QUIZ_CHARS)}
"""


def build_next_suggestions(question: str, related_points):
    suggestions = []

    if related_points:
        suggestions.append(f"优先复习：{'、'.join(related_points[:3])}")

    if "递归" in question:
        suggestions.append("画出递归调用栈，标注每次进入函数和返回函数的位置。")
    elif "遍历" in question or "二叉树" in question:
        suggestions.append("画一棵三层二叉树，分别手写前序、中序、后序和层序遍历结果。")
    elif "代码" in question or "指针" in question:
        suggestions.append("用断点调试关键变量，观察指针或函数参数在每一步的变化。")
    else:
        suggestions.append("先复述概念，再用一个小例子验证理解。")

    return suggestions[:3]


def run_tutor_agent_legacy(
    question: str,
    profile=None,
    diagnosis=None,
    quiz_summary=None,
    chat_history=None,
    course_id=None,
    student_id=None,
):
    """
    智能辅导问答（旧版固定检索流程，保留用于工具调用失败或 EDUAGENT_TUTOR_TOOLS=0 回退）：
    1. 根据学生问题 + 当前画像/诊断/练习结果构建检索 query
    2. 复用 RAG 知识库检索
    3. 调用 Tutor Agent 生成个性化辅导回答
    """
    question = (question or "").strip()

    if not question:
        return {
            "answer": "请先输入一个具体的数据结构学习问题。",
            "sources": [],
            "related_points": [],
            "next_suggestions": ["可以从“二叉树遍历”“递归终止条件”“链表指针变化”等问题开始提问。"]
        }

    # 可选：让辅导也基于上传教材。course_id 为空时与原来完全一致。
    active_course = course_profile(int(course_id)) if course_id else None
    if course_id and active_course is None:
        raise ValueError("课程不存在或尚未生成课程画像")

    tutor_query = build_tutor_query(
        question=question,
        profile=profile,
        diagnosis=diagnosis,
        quiz_summary=quiz_summary,
    )

    if course_id:
        rag_result = retrieve_course_knowledge(
            course_id,
            tutor_query,
            top_k=COURSE_RAG_TOP_K,
            max_context_chars=COURSE_TUTOR_CONTEXT_CHARS,
            confidence_query=question,
        )
        context_limit = COURSE_TUTOR_CONTEXT_CHARS
    else:
        rag_result = retrieve_knowledge(
            tutor_query,
            top_k=RAG_TOP_K,
            max_context_chars=MAX_TUTOR_CONTEXT_CHARS
        )
        context_limit = MAX_TUTOR_CONTEXT_CHARS

    related_points = extract_related_points(diagnosis)

    answer = call_llm(apply_course_context(tutor_prompt(
        question=question,
        profile=to_prompt_text(profile, MAX_PROFILE_CHARS),
        diagnosis=to_prompt_text(diagnosis, MAX_DIAGNOSIS_CHARS),
        quiz_summary=to_prompt_text(quiz_summary, MAX_TUTOR_QUIZ_CHARS),
        chat_history=to_prompt_text(chat_history, MAX_TUTOR_HISTORY_CHARS),
        context=truncate_text(rag_result["context"], context_limit),
    ), active_course))

    if course_id:
        suggestions = [f"优先复习：{'、'.join(related_points[:3])}"] if related_points else []
        suggestions.append("结合课程目录定位本节，再用一个小例子复述核心概念。")
        next_suggestions = suggestions[:3]
    else:
        next_suggestions = build_next_suggestions(question, related_points)

    return {
        "answer": answer,
        "sources": rag_result["sources"],
        "related_points": related_points,
        "next_suggestions": next_suggestions
    }


def tutor_tools_enabled() -> bool:
    """工具调用默认开启；SDK 后端或显式关闭时回退固定检索流程。"""
    if os.getenv('EDUAGENT_TUTOR_TOOLS', '1').strip().lower() in ('0', 'false', 'off', 'no'):
        return False
    return llm_backend() != 'sdk'


def run_tutor_agent(
    question: str,
    profile=None,
    diagnosis=None,
    quiz_summary=None,
    chat_history=None,
    course_id=None,
    student_id=None,
):
    """智能辅导：默认让模型自主决定是否调用只读工具，失败时回退固定检索。"""
    if tutor_tools_enabled():
        try:
            from .tutor_graph import run_tutor_graph
            return run_tutor_graph(
                question,
                profile=profile,
                diagnosis=diagnosis,
                quiz_summary=quiz_summary,
                chat_history=chat_history,
                course_id=course_id,
                student_id=student_id,
            )
        except ImportError:
            # 未安装 langgraph-tools 依赖时保持旧行为，不影响服务启动。
            pass

    return run_tutor_agent_legacy(
        question,
        profile=profile,
        diagnosis=diagnosis,
        quiz_summary=quiz_summary,
        chat_history=chat_history,
        course_id=course_id,
        student_id=student_id,
    )


def run_full_agent_legacy(user_input: str, on_progress=None, course_id=None):
    """
    一键生成完整学习方案（旧版顺序编排，保留用于 EDUAGENT_ORCHESTRATOR=legacy 回退）：
    1. 学习画像
    2. 第一次知识库检索
    3. 薄弱点诊断
    4. 第二次知识库检索
    5. 学习路径
    6. 讲解文档
    7. 思维导图
    8. 练习题
    9. 代码案例
    10. 拓展阅读
    11. 内容审核
    """

    # 可选：使用上传教材生成的课程包。course_id 为空时行为与原来完全一致。
    active_course = course_profile(int(course_id)) if course_id else None
    if course_id and active_course is None:
        raise ValueError("课程不存在或尚未生成课程画像")

    def ask(prompt):
        return call_llm(apply_course_context(prompt, active_course))

    def retrieve(query, **kwargs):
        if course_id:
            kwargs['top_k'] = max(int(kwargs.get('top_k') or 0), COURSE_RAG_TOP_K)
            kwargs['max_context_chars'] = max(int(kwargs.get('max_context_chars') or 0),
                                              COURSE_MAX_CONTEXT_CHARS)
            kwargs.setdefault('confidence_query', user_input)
            return retrieve_course_knowledge(course_id, query, **kwargs)
        return retrieve_knowledge(query, **kwargs)

    context_budget = COURSE_MAX_CONTEXT_CHARS if course_id else MAX_CONTEXT_CHARS

    def section_budget(chars):
        """课程包路径给每个下游智能体更大的一段上下文，内置课程保持原值。"""
        return int(chars * COURSE_CONTEXT_SCALE) if course_id else chars

    # 1. 学习画像智能体
    def step(key, operation, *args, **kwargs):
        if on_progress:
            on_progress(key, 'running')
        try:
            value = operation(*args, **kwargs)
        except Exception:
            if on_progress:
                on_progress(key, 'failed')
            raise
        if on_progress:
            on_progress(key, 'done')
        return value

    profile_raw = step('profile', ask,profile_prompt(user_input))
    profile = extract_json(profile_raw)
    profile_for_prompt = truncate_text(profile_raw, MAX_PROFILE_CHARS)

    # 2. 第一次 RAG：根据用户输入 + 画像检索知识库
    first_query = build_rag_query(user_input, profile_for_prompt)
    rag_result_1 = step('rag1', retrieve,
        first_query,
        top_k=RAG_TOP_K,
        max_context_chars=MAX_CONTEXT_CHARS
    )
    context_1 = truncate_text(rag_result_1["context"], context_budget)

    # 3. 薄弱点诊断智能体
    diagnosis_raw = step('diagnosis', ask,diagnosis_prompt(profile_for_prompt, context_1))
    diagnosis = deduplicate_diagnosis(extract_json(diagnosis_raw))
    diagnosis_for_prompt = to_prompt_text(diagnosis, MAX_DIAGNOSIS_CHARS)

    # 4. 第二次 RAG：结合薄弱点重新检索，提升准确性
    second_query = build_rag_query(user_input, profile_for_prompt, diagnosis_for_prompt)
    rag_result_2 = step('rag2', retrieve,
        second_query,
        top_k=RAG_TOP_K,
        max_context_chars=MAX_CONTEXT_CHARS
    )
    context_2 = truncate_text(rag_result_2["context"], context_budget)
 
    planner_context = truncate_text(context_2, section_budget(2200))

    doc_context = truncate_text(context_2, section_budget(2200))

    quiz_context = truncate_text(context_2, section_budget(1800))

    code_context = truncate_text(context_2, section_budget(1800))

    mindmap_context = truncate_text(context_2, section_budget(1200))

    reading_context = truncate_text(context_2, section_budget(1000))

    with ThreadPoolExecutor(max_workers=6) as executor:

        future_plan = executor.submit(
            step, 'plan', ask,
            planner_prompt(profile_for_prompt,
                            diagnosis_for_prompt,
                            planner_context)
        )

        future_doc = executor.submit(
            step, 'doc', ask,
            doc_prompt(profile_for_prompt,
                        diagnosis_for_prompt,
                        doc_context)
        )

        future_mindmap = executor.submit(
            step, 'mindmap', ask,
            mindmap_prompt(profile_for_prompt,
                            diagnosis_for_prompt,
                            mindmap_context)
        )

        future_quiz = executor.submit(
            step, 'quiz', ask,
            quiz_prompt(profile_for_prompt,
                        diagnosis_for_prompt,
                        quiz_context)
        )

        future_code = executor.submit(
            step, 'code', ask,
            code_prompt(profile_for_prompt,
                        diagnosis_for_prompt,
                        code_context)
        )

        future_reading = executor.submit(
            step, 'reading', ask,
            reading_prompt(profile_for_prompt,
                            diagnosis_for_prompt,
                            reading_context)
        )

    plan = future_plan.result()
    doc = future_doc.result()
    mindmap = future_mindmap.result()

    quiz_raw = future_quiz.result()
    quiz = extract_json(quiz_raw)

    code = future_code.result()
    reading = future_reading.result()
    

    # 11. 内容审核智能体
    generated_result_for_verify = f"""
学习路径：
{truncate_text(plan, MAX_VERIFY_SECTION_CHARS)}

讲解文档：
{truncate_text(doc, MAX_VERIFY_SECTION_CHARS)}

思维导图：
{truncate_text(mindmap, MAX_VERIFY_SECTION_CHARS)}

练习题：
{truncate_text(quiz_raw, MAX_VERIFY_SECTION_CHARS)}

代码案例：
{truncate_text(code, MAX_VERIFY_SECTION_CHARS)}

拓展阅读：
{truncate_text(reading, MAX_VERIFY_SECTION_CHARS)}
"""

    verify_raw = step('verify', ask,
        verify_prompt(
            profile=profile_for_prompt,
            diagnosis=diagnosis_for_prompt,
            context=truncate_text(context_2, MAX_VERIFY_CONTEXT_CHARS),
            generated_result=generated_result_for_verify
        )
    )
    verify = extract_json(verify_raw)

    return {
        "profile": profile,
        "diagnosis": diagnosis,
        "knowledge_sources": rag_result_2["sources"],
        "plan": plan,
        "resources": {
            "doc": doc,
            "mindmap": mindmap,
            "quiz": quiz,
            "code": code,
            "reading": reading
        },
        "verify": verify
    }


def run_full_agent(user_input: str, on_progress=None, course_id=None):
    """一键生成完整学习方案（默认使用 LangGraph 编排）。

    参数和返回结构与 ``run_full_agent_legacy`` 完全一致，因此 ``main.py``、
    前端和既有测试无需改动。设置 ``EDUAGENT_ORCHESTRATOR=legacy`` 可回退旧实现。
    """
    if os.getenv('EDUAGENT_ORCHESTRATOR', 'graph').strip().lower() == 'legacy':
        return run_full_agent_legacy(user_input, on_progress=on_progress, course_id=course_id)

    # 延迟导入：避免所有导入 agent 的路径都加载 LangGraph/langchain-core。
    from .agent_graph import run_plan_graph
    return run_plan_graph(user_input, on_progress=on_progress, course_id=course_id)
