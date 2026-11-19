import os
import threading
import time
import unittest
from unittest.mock import patch

from backend import agent
from backend.agent import run_full_agent
from backend.agent_graph import PLAN_GRAPH
from backend.generation_progress import Progress, STAGES


RETRIEVAL = {'context': '课程上下文', 'sources': [{'filename': 'linked-list.md'}]}


class AgentGraphTests(unittest.TestCase):
    def run_with_mocks(self, llm=None, on_progress=None, course_id=None):
        with patch('backend.agent.call_llm', side_effect=llm or (lambda prompt: '{}')), \
                patch('backend.agent.retrieve_knowledge',
                      return_value=dict(RETRIEVAL)) as knowledge, \
                patch('backend.agent.retrieve_course_knowledge',
                      return_value=dict(RETRIEVAL)) as course:
            result = run_full_agent('复习链表', on_progress=on_progress, course_id=course_id)
        return result, knowledge, course

    def test_graph_nodes_cover_the_whole_pipeline(self):
        nodes = set(PLAN_GRAPH.get_graph().nodes)
        for name in ('profile', 'rag1', 'diagnosis', 'rag2', 'plan', 'doc',
                     'mindmap', 'quiz', 'code', 'reading', 'verify'):
            self.assertIn(name, nodes)

    def test_graph_result_matches_legacy_orchestrator(self):
        graph_result, _, _ = self.run_with_mocks()
        with patch.dict(os.environ, {'EDUAGENT_ORCHESTRATOR': 'legacy'}):
            legacy_result, _, _ = self.run_with_mocks()
        self.assertEqual(graph_result, legacy_result)
        self.assertEqual(sorted(graph_result),
                         ['diagnosis', 'knowledge_sources', 'plan', 'profile', 'resources', 'verify'])
        self.assertEqual(graph_result['knowledge_sources'], RETRIEVAL['sources'])

    def test_progress_reaches_91_before_save_and_failure_marks_stage(self):
        events = []
        self.run_with_mocks(on_progress=Progress(events.append))
        self.assertEqual(events[0]['percent'], 0)
        self.assertEqual(events[-1]['percent'], 91)
        self.assertEqual(events[-1]['stages'][-1]['status'], 'pending')
        for key, _ in STAGES[:-1]:
            statuses = [next(s['status'] for s in e['stages'] if s['key'] == key) for e in events]
            self.assertIn('running', statuses)
            self.assertEqual(statuses[-1], 'done')

        failed = []
        with patch('backend.agent.call_llm',
                   side_effect=['{}', RuntimeError('private upstream detail')]):
            with self.assertRaises(RuntimeError):
                run_full_agent('复习链表', on_progress=Progress(failed.append))
        last = {stage['key']: stage['status'] for stage in failed[-1]['stages']}
        self.assertEqual(last['diagnosis'], 'failed')
        self.assertEqual(last['profile'], 'done')
        self.assertEqual(last['rag1'], 'done')
        self.assertEqual(failed[-1]['percent'], 16)

    def test_six_resource_nodes_run_concurrently(self):
        active = peak = 0
        lock = threading.Lock()

        def slow(prompt):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            time.sleep(0.05)
            with lock:
                active -= 1
            return '{}'

        self.run_with_mocks(llm=slow)
        self.assertGreaterEqual(peak, 3, 'resource nodes should overlap')

    def test_course_scope_uses_course_retrieval_and_requires_a_profile(self):
        with patch('backend.agent.course_profile', return_value={'course_name': '操作系统'}):
            result, knowledge, course = self.run_with_mocks(course_id=7)
        knowledge.assert_not_called()
        self.assertEqual(course.call_count, 2)
        for call in course.call_args_list:
            self.assertEqual(call.args[0], 7)
            self.assertGreaterEqual(call.kwargs['top_k'], agent.COURSE_RAG_TOP_K)
            self.assertGreaterEqual(call.kwargs['max_context_chars'],
                                    agent.COURSE_MAX_CONTEXT_CHARS)
            self.assertEqual(call.kwargs['confidence_query'], '复习链表')
        self.assertEqual(result['knowledge_sources'], RETRIEVAL['sources'])

        with patch('backend.agent.course_profile', return_value=None):
            with self.assertRaises(ValueError):
                run_full_agent('复习链表', course_id=9)

    def test_verify_receives_all_parallel_resource_outputs(self):
        prompts = []
        markers = (('plan', 'Planner Agent（'), ('doc', 'Doc Agent（'),
                   ('mindmap', 'MindMap Agent（'), ('quiz', 'Quiz Agent（'),
                   ('code', 'Code Agent（'), ('reading', 'Reading Agent（'))

        def fake(prompt):
            prompts.append(prompt)
            for name, marker in markers:
                if marker in prompt:
                    return f'OUT-{name}'
            return '{}'

        self.run_with_mocks(llm=fake)
        verify_prompt = next(p for p in prompts if 'Verifier Agent（' in p)
        for name, _ in markers:
            self.assertIn(f'OUT-{name}', verify_prompt)

    def test_legacy_switch_uses_old_implementation(self):
        with patch.dict(os.environ, {'EDUAGENT_ORCHESTRATOR': 'legacy'}), \
                patch('backend.agent.run_full_agent_legacy',
                      return_value={'plan': 'legacy'}) as legacy:
            self.assertEqual(run_full_agent('复习链表'), {'plan': 'legacy'})
        legacy.assert_called_once_with('复习链表', on_progress=None, course_id=None)

    def test_default_switch_calls_the_graph(self):
        with patch.dict(os.environ, {'EDUAGENT_ORCHESTRATOR': 'graph'}), \
                patch('backend.agent_graph.run_plan_graph',
                      return_value={'plan': 'graph'}) as graph:
            self.assertEqual(run_full_agent('复习链表'), {'plan': 'graph'})
        graph.assert_called_once_with('复习链表', on_progress=None, course_id=None)
