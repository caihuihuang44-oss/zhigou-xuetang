import json
import os
import unittest
from unittest.mock import patch

from langchain_core.messages import AIMessage

from backend import agent
from backend.tutor_graph import MAX_TOOL_ROUNDS, build_tools, run_tutor_graph


RETRIEVAL = {
    'context': '【01_链表.md / 单链表插入】先找到前驱结点，再修改 next 指针。',
    'sources': [{'filename': '01_链表.md', 'chunk_id': 'linked-1', 'title': '单链表插入',
                 'score': 3, 'preview': '先找到前驱结点'}],
    'low_confidence': False,
}


class ScriptedModel:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def invoke(self, messages):
        self.calls += 1
        if not self.responses:
            return AIMessage(content='默认回答')
        return self.responses.pop(0)


def tool_call(name='search_course_notes', args=None, call_id='call_1'):
    return AIMessage(content='', tool_calls=[{
        'name': name, 'args': args if args is not None else {'topic': '链表插入'},
        'id': call_id, 'type': 'tool_call',
    }])


class ToolDefinitionTests(unittest.TestCase):
    def test_search_tool_returns_context_and_records_sources(self):
        trace, sources = [], []
        with patch('backend.tutor_graph.retrieve_knowledge',
                   return_value=dict(RETRIEVAL)) as retrieve:
            tools = build_tools('7', None, trace, sources)
            payload = json.loads(tools[0].invoke({'topic': '链表插入'}))

        self.assertIn('前驱结点', payload['context'])
        self.assertEqual(payload['sources'][0]['chunk_id'], 'linked-1')
        self.assertEqual(sources[0]['chunk_id'], 'linked-1')
        self.assertEqual(trace[0]['tool'], 'search_course_notes')
        self.assertTrue(trace[0]['ok'])
        self.assertEqual(retrieve.call_args.args[0], '链表插入')

    def test_course_search_uses_course_retrieval(self):
        trace, sources = [], []
        result = {**RETRIEVAL, 'course_id': 7, 'low_confidence': True}
        with patch('backend.tutor_graph.retrieve_course_knowledge',
                   return_value=result) as retrieve:
            tools = build_tools('7', 7, trace, sources)
            payload = json.loads(tools[0].invoke({'topic': '死锁'}))

        self.assertTrue(payload['low_confidence'])
        self.assertEqual(retrieve.call_args.args[0], 7)
        self.assertEqual(retrieve.call_args.kwargs['confidence_query'], '死锁')

    def test_quiz_tool_is_scoped_to_the_current_student(self):
        rows = [{'total_score': 5, 'score': 4, 'create_time': '2026-11-17 00:00:00',
                 'knowledge_point': '链表'}]
        trace, sources = [], []
        with patch('backend.tutor_graph.get_quiz_history', return_value=rows) as history:
            tools = build_tools('7', None, trace, sources)
            payload = json.loads(tools[1].invoke({}))

        self.assertEqual(history.call_args.args[0], '7')
        self.assertEqual(payload['latest'][0]['percent'], 80)
        self.assertEqual(trace[0]['tool'], 'lookup_quiz_record')


class TutorGraphTests(unittest.TestCase):
    def test_tool_call_then_answer_collects_sources_and_trace(self):
        bound = ScriptedModel([tool_call(), AIMessage(content='根据课程资料，先找到前驱结点。')])
        diagnosis = {'diagnosis': [{'knowledge_point': '链表', 'priority': '高'}]}
        with patch('backend.tutor_graph._bind_model', return_value=bound), \
                patch('backend.tutor_graph.retrieve_knowledge',
                      return_value=dict(RETRIEVAL)):
            result = run_tutor_graph('链表插入怎么做？', student_id='7', diagnosis=diagnosis)

        self.assertEqual(result['answer'], '根据课程资料，先找到前驱结点。')
        self.assertEqual(result['sources'][0]['chunk_id'], 'linked-1')
        self.assertEqual(result['tool_trace'][0]['tool'], 'search_course_notes')
        self.assertIn('链表', result['related_points'])
        self.assertEqual(bound.calls, 2)

    def test_no_tool_call_answers_directly(self):
        bound = ScriptedModel([AIMessage(content='你好，我是你的数据结构学习助手。')])
        with patch('backend.tutor_graph._bind_model', return_value=bound):
            result = run_tutor_graph('你好', student_id='7')

        self.assertTrue(result['answer'].startswith('你好'))
        self.assertEqual(result['sources'], [])
        self.assertEqual(result['tool_trace'], [])

    def test_tool_round_limit_forces_a_final_answer(self):
        bound = ScriptedModel([tool_call(call_id=f'call_{i}') for i in range(MAX_TOOL_ROUNDS + 1)])
        plain = ScriptedModel([AIMessage(content='最终汇总回答')])
        with patch('backend.tutor_graph._bind_model', return_value=bound), \
                patch('backend.tutor_graph._plain_model', return_value=plain), \
                patch('backend.tutor_graph.retrieve_knowledge',
                      return_value=dict(RETRIEVAL)):
            result = run_tutor_graph('链表插入', student_id='7')

        self.assertEqual(result['answer'], '最终汇总回答')
        self.assertEqual(bound.calls, MAX_TOOL_ROUNDS + 1)
        self.assertEqual(plain.calls, 1)
        self.assertEqual(len(result['tool_trace']), MAX_TOOL_ROUNDS)

    def test_invalid_tool_arguments_do_not_crash_the_turn(self):
        bad_call = tool_call(args={'topic': ''})
        bound = ScriptedModel([bad_call, AIMessage(content='请告诉我具体知识点。')])
        with patch('backend.tutor_graph._bind_model', return_value=bound):
            result = run_tutor_graph('帮我看看', student_id='7')

        self.assertEqual(result['answer'], '请告诉我具体知识点。')
        self.assertEqual(result['tool_trace'], [])

    def test_missing_course_raises(self):
        with patch('backend.tutor_graph.course_profile', return_value=None):
            with self.assertRaises(ValueError):
                run_tutor_graph('链表', course_id=9, student_id='7')


class TutorSwitchTests(unittest.TestCase):
    def test_public_message_restores_tool_trace(self):
        from backend.tutor_service import public_tutor_message

        restored = public_tutor_message({
            'message': '回答',
            'metadata_json': '{"tool_trace": [{"tool": "search_course_notes", "ok": true}]}',
        })
        self.assertEqual(restored['tool_trace'][0]['tool'], 'search_course_notes')
        self.assertTrue(restored['tool_trace'][0]['ok'])

    def test_disabled_tools_fall_back_to_legacy(self):
        with patch.dict(os.environ, {'EDUAGENT_TUTOR_TOOLS': '0'}), \
                patch('backend.agent.run_tutor_agent_legacy',
                      return_value={'answer': 'legacy'}) as legacy:
            self.assertEqual(agent.run_tutor_agent('问题', student_id='7'), {'answer': 'legacy'})
        legacy.assert_called_once()

    def test_default_uses_the_tool_graph(self):
        with patch.dict(os.environ, {'EDUAGENT_TUTOR_TOOLS': '1',
                                     'EDUAGENT_LLM_BACKEND': 'langchain'}), \
                patch('backend.tutor_graph.run_tutor_graph',
                      return_value={'answer': 'graph'}) as graph:
            self.assertEqual(agent.run_tutor_agent('问题', student_id='7'), {'answer': 'graph'})
        graph.assert_called_once_with(
            '问题', profile=None, diagnosis=None, quiz_summary=None,
            chat_history=None, course_id=None, student_id='7')
