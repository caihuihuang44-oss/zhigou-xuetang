"""Function-calling tutor loop built with LangGraph.

The tutor decides whether it needs course notes or the student's own quiz
records, calls the matching read-only tool, and answers from the tool result.
The loop is capped, tool arguments are validated, and any tool failure is
reported back to the model instead of crashing the request.

Set ``EDUAGENT_TUTOR_TOOLS=0`` (or ``EDUAGENT_LLM_BACKEND=sdk``) to fall back to
the fixed retrieval pipeline in ``agent.run_tutor_agent_legacy``.
"""
import json
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, TypedDict

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from langchain_core.tools import tool
from langgraph.graph import END, START, StateGraph
from langgraph.prebuilt import ToolNode
from pydantic import BaseModel, Field

from . import agent
from .course_pack.retrieval import course_profile, retrieve_course_knowledge
from .database import get_quiz_history
from .knowledge import retrieve_knowledge
from .llm import get_chat_model


MAX_TOOL_ROUNDS = 2
MAX_TOOL_OUTPUT_CHARS = 4000
MAX_SOURCES = 6
MAX_TRACE_ITEMS = 10
BEIJING = timezone(timedelta(hours=8))

TOOL_RULES = """
【工具使用规则】
1. 需要教材依据、概念解释或代码示例时，先调用 search_course_notes 工具，不要凭记忆编造知识库内容。
2. 学生询问自己的练习成绩、错题或学习记录时，调用 lookup_quiz_record（不需要参数）。
3. 寒暄、澄清或无需课程依据的问题可以直接回答，不必调用工具。
4. 最多调用 2 轮工具；拿到结果后必须基于结果作答，依据不足要明确说明。
5. 工具返回的 sources 是引用来源，回答中不要编造新的来源。
"""


class TutorState(TypedDict, total=False):
    messages: list
    question: str
    student_id: str
    course_id: Optional[int]
    active_course: Any
    profile: Any
    diagnosis: Any
    quiz_summary: Any
    chat_history: Any
    tool_rounds: int
    tool_trace: list
    sources: list


class SearchNotesArgs(BaseModel):
    topic: str = Field(min_length=1, max_length=200,
                       description="要检索的课程知识点，例如：链表插入、二叉树遍历")


def _text(message) -> str:
    content = getattr(message, "content", message)
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text = item.get("text") or item.get("content")
                if isinstance(text, str):
                    parts.append(text)
        return "".join(parts)
    return "" if content is None else str(content)


def _beijing_time(value) -> str:
    text = str(value or "").strip()
    if not text:
        return ""
    try:
        stamp = datetime.strptime(text, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except ValueError:
        return text
    return stamp.astimezone(BEIJING).strftime("%Y-%m-%d %H:%M")


def _record(trace: List[Dict[str, Any]], name: str, args: Dict[str, Any],
            started: float, ok: bool = True, error: str = "") -> None:
    entry = {'tool': name, 'args': args, 'ok': ok,
             'duration_ms': int((time.perf_counter() - started) * 1000)}
    if error:
        entry['error'] = error
    trace.append(entry)


def _append_sources(target: List[Dict[str, Any]], items) -> None:
    seen = {(item.get('filename'), item.get('chunk_id'))
            for item in target if isinstance(item, dict)}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        key = (item.get('filename'), item.get('chunk_id'))
        if key in seen:
            continue
        seen.add(key)
        target.append(item)
        if len(target) >= MAX_SOURCES:
            return


def build_tools(student_id: str, course_id: Optional[int],
                trace: List[Dict[str, Any]], sources: List[Dict[str, Any]]):
    """请求级工具：闭包绑定当前学生/课程，模型无法越权访问其他账号。"""

    @tool('search_course_notes', args_schema=SearchNotesArgs)
    def search_course_notes(topic: str) -> str:
        """检索《数据结构》课程知识库，返回相关教材段落与来源。"""
        started = time.perf_counter()
        try:
            if course_id:
                result = retrieve_course_knowledge(
                    course_id, topic,
                    top_k=agent.COURSE_RAG_TOP_K,
                    max_context_chars=agent.COURSE_TUTOR_CONTEXT_CHARS,
                    confidence_query=topic,
                )
            else:
                result = retrieve_knowledge(
                    topic,
                    top_k=agent.RAG_TOP_K,
                    max_context_chars=agent.MAX_TUTOR_CONTEXT_CHARS,
                )
            _append_sources(sources, result.get('sources'))
            _record(trace, 'search_course_notes', {'topic': topic}, started)
            return json.dumps({
                'context': str(result.get('context') or '')[:MAX_TOOL_OUTPUT_CHARS],
                'sources': (result.get('sources') or [])[:5],
                'low_confidence': bool(result.get('low_confidence')),
                'note': 'context 为空或 low_confidence 为 true 时，请说明知识库依据不足。',
            }, ensure_ascii=False)
        except Exception as exc:
            _record(trace, 'search_course_notes', {'topic': topic}, started,
                    False, type(exc).__name__)
            return json.dumps({'error': '课程知识库检索暂时不可用。'}, ensure_ascii=False)

    @tool('lookup_quiz_record')
    def lookup_quiz_record() -> str:
        """查询当前学生最近三次练习成绩，不需要任何参数。"""
        started = time.perf_counter()
        try:
            rows = list(get_quiz_history(str(student_id)))
            records = []
            for row in rows[:3]:
                total = int(row['total_score'] or 0)
                score = int(row['score'] or 0)
                records.append({
                    'time': _beijing_time(row['create_time']),
                    'score': score,
                    'total': total,
                    'percent': round(score * 100 / total) if total else None,
                    'knowledge_point': str(row['knowledge_point'] or ''),
                })
            _record(trace, 'lookup_quiz_record', {}, started)
            payload = {'attempt_count': len(rows), 'latest': records}
            return json.dumps(payload, ensure_ascii=False)[:MAX_TOOL_OUTPUT_CHARS]
        except Exception as exc:
            _record(trace, 'lookup_quiz_record', {}, started, False, type(exc).__name__)
            return json.dumps({'error': '练习记录查询暂时不可用。'}, ensure_ascii=False)

    return [search_course_notes, lookup_quiz_record]


def build_system_prompt(state: TutorState) -> str:
    prompt = agent.tutor_prompt(
        question=state['question'],
        profile=agent.to_prompt_text(state.get('profile'), agent.MAX_PROFILE_CHARS),
        diagnosis=agent.to_prompt_text(state.get('diagnosis'), agent.MAX_DIAGNOSIS_CHARS),
        quiz_summary=agent.to_prompt_text(state.get('quiz_summary'), agent.MAX_TUTOR_QUIZ_CHARS),
        chat_history=agent.to_prompt_text(state.get('chat_history'), agent.MAX_TUTOR_HISTORY_CHARS),
        context='（本轮不预检索；需要课程依据时请调用 search_course_notes 工具。）',
    )
    return agent.apply_course_context(prompt + TOOL_RULES, state.get('active_course'))


def _bind_model(tools):
    return get_chat_model().bind_tools(tools)


def _plain_model():
    return get_chat_model()


def _last_ai(messages):
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return message
    return None


def build_tutor_graph(tools):
    bound_model = _bind_model(tools)
    tool_node = ToolNode(tools, handle_tool_errors=True)

    def chatbot(state: TutorState):
        response = bound_model.invoke(list(state['messages']))
        return {'messages': list(state['messages']) + [response]}

    def run_tools(state: TutorState):
        result = tool_node.invoke({'messages': list(state['messages'])})
        return {
            'messages': list(state['messages']) + list(result['messages']),
            'tool_rounds': int(state.get('tool_rounds') or 0) + 1,
        }

    def summarize(state: TutorState):
        messages = list(state['messages'])
        # 最后一轮若仍是工具调用，先丢弃未配对的 AI 消息，避免供应商拒绝请求。
        while messages and isinstance(messages[-1], AIMessage) and getattr(messages[-1], 'tool_calls', None):
            messages.pop()
        messages.append(HumanMessage(content='请基于以上信息直接给出最终回答，不要再调用工具。'))
        response = _plain_model().invoke(messages)
        return {'messages': messages + [response]}

    def route(state: TutorState):
        last = state['messages'][-1]
        if not isinstance(last, AIMessage) or not getattr(last, 'tool_calls', None):
            return 'end'
        if int(state.get('tool_rounds') or 0) >= MAX_TOOL_ROUNDS:
            return 'summarize'
        return 'tools'

    graph = StateGraph(TutorState)
    graph.add_node('chatbot', chatbot)
    graph.add_node('tools', run_tools)
    graph.add_node('summarize', summarize)
    graph.add_edge(START, 'chatbot')
    graph.add_conditional_edges('chatbot', route,
                                {'tools': 'tools', 'summarize': 'summarize', 'end': END})
    graph.add_edge('tools', 'chatbot')
    graph.add_edge('summarize', END)
    return graph.compile()


def run_tutor_graph(question, profile=None, diagnosis=None, quiz_summary=None,
                    chat_history=None, course_id=None, student_id=None):
    question = (question or '').strip()
    if not question:
        return {
            'answer': '请先输入一个具体的数据结构学习问题。',
            'sources': [],
            'related_points': [],
            'next_suggestions': ['可以从“二叉树遍历”“递归终止条件”“链表指针变化”等问题开始提问。'],
            'tool_trace': [],
        }

    active_course = course_profile(int(course_id)) if course_id else None
    if course_id and active_course is None:
        raise ValueError('课程不存在或尚未生成课程画像')

    trace: List[Dict[str, Any]] = []
    sources: List[Dict[str, Any]] = []
    tools = build_tools(str(student_id or ''), int(course_id) if course_id else None,
                        trace, sources)
    state: TutorState = {
        'question': question,
        'student_id': str(student_id or ''),
        'course_id': int(course_id) if course_id else None,
        'active_course': active_course,
        'profile': profile,
        'diagnosis': diagnosis,
        'quiz_summary': quiz_summary,
        'chat_history': chat_history,
        'tool_rounds': 0,
        'tool_trace': trace,
        'sources': sources,
    }
    state['messages'] = [SystemMessage(content=build_system_prompt(state)),
                         HumanMessage(content=question)]

    final = build_tutor_graph(tools).invoke(state, config={'recursion_limit': 12})
    last = _last_ai(final.get('messages') or [])
    answer = _text(last).strip() if last is not None else ''
    if not answer:
        answer = '抱歉，本次未能生成有效回答，请换个问法或稍后重试。'

    related_points = agent.extract_related_points(diagnosis)
    if course_id:
        suggestions = [f"优先复习：{'、'.join(related_points[:3])}"] if related_points else []
        suggestions.append('结合课程目录定位本节，再用一个小例子复述核心概念。')
        next_suggestions = suggestions[:3]
    else:
        next_suggestions = agent.build_next_suggestions(question, related_points)

    return {
        'answer': answer,
        'sources': sources[:MAX_SOURCES],
        'related_points': related_points,
        'next_suggestions': next_suggestions,
        'tool_trace': trace[:MAX_TRACE_ITEMS],
    }
