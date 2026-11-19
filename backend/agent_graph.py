"""LangGraph orchestration for the full learning-plan pipeline.

This module only replaces the *structure* of ``run_full_agent``: every node
still calls the original prompt builders, retrieval helpers and ``call_llm``
through ``backend.agent``. That keeps three things unchanged:

1. the NDJSON progress contract (``on_progress(key, 'running'|'done'|'failed')``);
2. the patch points used by the existing test-suite
   (``backend.agent.call_llm``, ``backend.agent.retrieve_knowledge``,
   ``backend.agent.retrieve_course_knowledge``);
3. the dict returned to ``backend.main`` and the frontend.

Set ``EDUAGENT_ORCHESTRATOR=legacy`` to fall back to the previous sequential
implementation in ``backend.agent.run_full_agent_legacy``.
"""
from typing import Any, Dict, Optional, TypedDict

from langgraph.graph import END, START, StateGraph

from . import agent


RESOURCE_NODES = ('plan', 'doc', 'mindmap', 'quiz', 'code', 'reading')


class PlanState(TypedDict, total=False):
    """State shared by the plan graph. Plain values, no checkpointer needed."""

    user_input: str
    course_id: Optional[int]
    active_course: Any
    profile_raw: str
    profile: Any
    profile_for_prompt: str
    context_1: str
    rag1_sources: list
    diagnosis_raw: str
    diagnosis: Any
    diagnosis_for_prompt: str
    context_2: str
    rag2_sources: list
    plan: str
    doc: str
    mindmap: str
    quiz_raw: str
    quiz: Any
    code: str
    reading: str
    verify_raw: str
    verify: Any


# -------------------------------
# 通用步骤：进度 + 模型调用 + 检索
# -------------------------------

def _emit(config, key: str, status: str) -> None:
    on_progress = (config or {}).get('configurable', {}).get('on_progress')
    if on_progress:
        on_progress(key, status)


def _step(config, key: str, operation, *args, **kwargs):
    """与旧编排的 step() 一致：开始/失败/完成都会上报进度。"""
    _emit(config, key, 'running')
    try:
        value = operation(*args, **kwargs)
    except Exception:
        _emit(config, key, 'failed')
        raise
    _emit(config, key, 'done')
    return value


def _ask(state: PlanState, config, prompt: str) -> str:
    # 通过 agent 模块属性调用，保留 patch('backend.agent.call_llm') 的测试能力。
    return agent.call_llm(agent.apply_course_context(prompt, state.get('active_course')))


def _retrieve(state: PlanState, query: str, **kwargs) -> Dict[str, Any]:
    if state.get('course_id'):
        kwargs['top_k'] = max(int(kwargs.get('top_k') or 0), agent.COURSE_RAG_TOP_K)
        kwargs['max_context_chars'] = max(int(kwargs.get('max_context_chars') or 0),
                                          agent.COURSE_MAX_CONTEXT_CHARS)
        kwargs.setdefault('confidence_query', state['user_input'])
        return agent.retrieve_course_knowledge(state['course_id'], query, **kwargs)
    return agent.retrieve_knowledge(query, **kwargs)


def _context_budget(state: PlanState) -> int:
    return agent.COURSE_MAX_CONTEXT_CHARS if state.get('course_id') else agent.MAX_CONTEXT_CHARS


def _section_budget(state: PlanState, chars: int) -> int:
    """课程包路径给每个下游智能体更大的一段上下文，内置课程保持原值。"""
    return int(chars * agent.COURSE_CONTEXT_SCALE) if state.get('course_id') else chars


def _section(state: PlanState, chars: int) -> str:
    return agent.truncate_text(state.get('context_2', ''), _section_budget(state, chars))


# -------------------------------
# 顺序阶段
# -------------------------------

def profile_node(state: PlanState, config) -> Dict[str, Any]:
    raw = _step(config, 'profile', _ask, state, config,
                agent.profile_prompt(state['user_input']))
    return {
        'profile_raw': raw,
        'profile': agent.extract_json(raw),
        'profile_for_prompt': agent.truncate_text(raw, agent.MAX_PROFILE_CHARS),
    }


def rag1_node(state: PlanState, config) -> Dict[str, Any]:
    query = agent.build_rag_query(state['user_input'], state.get('profile_for_prompt', ''))
    result = _step(config, 'rag1', _retrieve, state, query,
                   top_k=agent.RAG_TOP_K, max_context_chars=agent.MAX_CONTEXT_CHARS)
    return {
        'context_1': agent.truncate_text(result['context'], _context_budget(state)),
        'rag1_sources': result.get('sources', []),
    }


def diagnosis_node(state: PlanState, config) -> Dict[str, Any]:
    raw = _step(config, 'diagnosis', _ask, state, config,
                agent.diagnosis_prompt(state.get('profile_for_prompt', ''),
                                       state.get('context_1', '')))
    diagnosis = agent.deduplicate_diagnosis(agent.extract_json(raw))
    return {
        'diagnosis_raw': raw,
        'diagnosis': diagnosis,
        'diagnosis_for_prompt': agent.to_prompt_text(diagnosis, agent.MAX_DIAGNOSIS_CHARS),
    }


def rag2_node(state: PlanState, config) -> Dict[str, Any]:
    query = agent.build_rag_query(state['user_input'],
                                  state.get('profile_for_prompt', ''),
                                  state.get('diagnosis_for_prompt', ''))
    result = _step(config, 'rag2', _retrieve, state, query,
                   top_k=agent.RAG_TOP_K, max_context_chars=agent.MAX_CONTEXT_CHARS)
    return {
        'context_2': agent.truncate_text(result['context'], _context_budget(state)),
        'rag2_sources': result.get('sources', []),
    }


# -------------------------------
# 并行资源生成（同一 superstep）
# -------------------------------

def plan_node(state: PlanState, config) -> Dict[str, Any]:
    prompt = agent.planner_prompt(state.get('profile_for_prompt', ''),
                                  state.get('diagnosis_for_prompt', ''),
                                  _section(state, 2200))
    return {'plan': _step(config, 'plan', _ask, state, config, prompt)}


def doc_node(state: PlanState, config) -> Dict[str, Any]:
    prompt = agent.doc_prompt(state.get('profile_for_prompt', ''),
                              state.get('diagnosis_for_prompt', ''),
                              _section(state, 2200))
    return {'doc': _step(config, 'doc', _ask, state, config, prompt)}


def mindmap_node(state: PlanState, config) -> Dict[str, Any]:
    prompt = agent.mindmap_prompt(state.get('profile_for_prompt', ''),
                                  state.get('diagnosis_for_prompt', ''),
                                  _section(state, 1200))
    return {'mindmap': _step(config, 'mindmap', _ask, state, config, prompt)}


def quiz_node(state: PlanState, config) -> Dict[str, Any]:
    prompt = agent.quiz_prompt(state.get('profile_for_prompt', ''),
                               state.get('diagnosis_for_prompt', ''),
                               _section(state, 1800))
    raw = _step(config, 'quiz', _ask, state, config, prompt)
    return {'quiz_raw': raw, 'quiz': agent.extract_json(raw)}


def code_node(state: PlanState, config) -> Dict[str, Any]:
    prompt = agent.code_prompt(state.get('profile_for_prompt', ''),
                               state.get('diagnosis_for_prompt', ''),
                               _section(state, 1800))
    return {'code': _step(config, 'code', _ask, state, config, prompt)}


def reading_node(state: PlanState, config) -> Dict[str, Any]:
    prompt = agent.reading_prompt(state.get('profile_for_prompt', ''),
                                  state.get('diagnosis_for_prompt', ''),
                                  _section(state, 1000))
    return {'reading': _step(config, 'reading', _ask, state, config, prompt)}


# -------------------------------
# 审核（等六个资源节点全部完成后执行）
# -------------------------------

def verify_node(state: PlanState, config) -> Dict[str, Any]:
    limit = agent.MAX_VERIFY_SECTION_CHARS
    generated_result = f"""
学习路径：
{agent.truncate_text(state.get('plan', ''), limit)}

讲解文档：
{agent.truncate_text(state.get('doc', ''), limit)}

思维导图：
{agent.truncate_text(state.get('mindmap', ''), limit)}

练习题：
{agent.truncate_text(state.get('quiz_raw', ''), limit)}

代码案例：
{agent.truncate_text(state.get('code', ''), limit)}

拓展阅读：
{agent.truncate_text(state.get('reading', ''), limit)}
"""
    raw = _step(config, 'verify', _ask, state, config,
                agent.verify_prompt(
                    profile=state.get('profile_for_prompt', ''),
                    diagnosis=state.get('diagnosis_for_prompt', ''),
                    context=agent.truncate_text(state.get('context_2', ''),
                                                agent.MAX_VERIFY_CONTEXT_CHARS),
                    generated_result=generated_result))
    return {'verify_raw': raw, 'verify': agent.extract_json(raw)}


# -------------------------------
# 建图
# -------------------------------

def build_plan_graph():
    graph = StateGraph(PlanState)
    graph.add_node('profile', profile_node)
    graph.add_node('rag1', rag1_node)
    graph.add_node('diagnosis', diagnosis_node)
    graph.add_node('rag2', rag2_node)
    graph.add_node('plan', plan_node)
    graph.add_node('doc', doc_node)
    graph.add_node('mindmap', mindmap_node)
    graph.add_node('quiz', quiz_node)
    graph.add_node('code', code_node)
    graph.add_node('reading', reading_node)
    graph.add_node('verify', verify_node)

    graph.add_edge(START, 'profile')
    graph.add_edge('profile', 'rag1')
    graph.add_edge('rag1', 'diagnosis')
    graph.add_edge('diagnosis', 'rag2')
    # rag2 之后六个资源节点在同一 superstep 并行执行，最后汇聚到 verify。
    for name in RESOURCE_NODES:
        graph.add_edge('rag2', name)
        graph.add_edge(name, 'verify')
    graph.add_edge('verify', END)
    return graph.compile()


PLAN_GRAPH = build_plan_graph()


def run_plan_graph(user_input: str, on_progress=None, course_id=None) -> Dict[str, Any]:
    """与 ``run_full_agent`` 完全相同的入参与返回结构。"""
    active_course = agent.course_profile(int(course_id)) if course_id else None
    if course_id and active_course is None:
        raise ValueError("课程不存在或尚未生成课程画像")

    initial: PlanState = {
        'user_input': user_input,
        'course_id': int(course_id) if course_id else None,
        'active_course': active_course,
    }
    final = PLAN_GRAPH.invoke(
        initial,
        config={'configurable': {'on_progress': on_progress}},
    )
    return {
        'profile': final.get('profile', {'raw': ''}),
        'diagnosis': final.get('diagnosis', {'raw': ''}),
        'knowledge_sources': final.get('rag2_sources', []),
        'plan': final.get('plan', ''),
        'resources': {
            'doc': final.get('doc', ''),
            'mindmap': final.get('mindmap', ''),
            'quiz': final.get('quiz', {'raw': ''}),
            'code': final.get('code', ''),
            'reading': final.get('reading', ''),
        },
        'verify': final.get('verify', {'raw': ''}),
    }
