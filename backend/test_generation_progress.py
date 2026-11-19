import asyncio
import json
import unittest
from unittest.mock import patch

from backend.agent import run_full_agent
from backend.generation_progress import Progress, stream_generation, STAGES


class GenerationProgressTests(unittest.TestCase):
    def test_real_steps_include_parallel_resources(self):
        events = []
        with patch('backend.agent.call_llm', return_value='{}'), patch(
                'backend.agent.retrieve_knowledge', return_value={'context': '', 'sources': []}):
            run_full_agent('测试', on_progress=Progress(events.append))
        self.assertEqual(events[0]['percent'], 0)
        self.assertEqual(events[-1]['percent'], 91)
        self.assertEqual(events[-1]['stages'][-1]['status'], 'pending')
        for key, _ in STAGES[:-1]:
            statuses = [next(s['status'] for s in e['stages'] if s['key'] == key) for e in events]
            self.assertIn('running', statuses)
            self.assertEqual(statuses[-1], 'done')

    def test_failure_does_not_complete(self):
        events = []
        with patch('backend.agent.call_llm', side_effect=RuntimeError('private upstream detail')):
            with self.assertRaises(RuntimeError):
                run_full_agent('测试', on_progress=Progress(events.append))
        self.assertEqual(events[-1]['stages'][0]['status'], 'failed')
        self.assertEqual(events[-1]['percent'], 0)

    def test_stream_failure_is_safe_and_success_follows_save(self):
        async def collect(response):
            return [json.loads(line) async for line in response.body_iterator]
        def success(progress):
            for key, _ in STAGES:
                progress(key, 'done')
            return {'plan_id': 42}
        events = asyncio.run(collect(stream_generation(success)))
        self.assertEqual(events[-2]['percent'], 100)
        self.assertEqual(events[-1]['payload']['plan_id'], 42)
        def failure(progress):
            progress('save', 'failed')
            raise RuntimeError('secret')
        with self.assertLogs(level='ERROR'):
            events = asyncio.run(collect(stream_generation(failure)))
        self.assertEqual(events[-1]['type'], 'error')
        self.assertNotIn('secret', str(events))
