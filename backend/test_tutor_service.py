"""Tutor retries save complete turns once, using temporary databases and fake models."""
import copy
import os
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from unittest.mock import patch

from backend import database as db
from backend import test_plans as fixtures
from backend import tutor_service
from backend.request_models import TutorChatRequest


ANSWER = {
    'answer': '先保存后继节点，再修改指针。',
    'sources': [{'filename': '链表.md', 'chunk_id': 'part-1', 'preview': '结点插入步骤'}],
    'related_points': ['链表'],
    'next_suggestions': ['画出指针变化'],
}


class TutorChatTests(unittest.TestCase):
    login = fixtures.PlanPersistenceTests.login

    def setUp(self):
        # The shared API fixture patches DB_PATH before importing main.
        dotenv_patch = patch('dotenv.load_dotenv', return_value=False)
        dotenv_patch.start()
        self.addCleanup(dotenv_patch.stop)
        env_patch = patch.dict(os.environ, {
            'LLM_API_KEY': 'tutor-test-key', 'LLM_BASE_URL': 'http://127.0.0.1:1/v1',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)
        fixtures.PlanPersistenceTests.setUp(self)
        agent_patch = patch('backend.main.run_tutor_agent', return_value=copy.deepcopy(ANSWER))
        self.agent = agent_patch.start()
        self.addCleanup(agent_patch.stop)
        errors_patch = patch('backend.main.traceback.print_exc')
        errors_patch.start()
        self.addCleanup(errors_patch.stop)

    def body(self, **changes):
        return {'request_id': str(uuid.uuid4()), 'question': '如何插入链表结点？', **changes}

    def post(self, body, headers=None):
        return self.client.post('/api/agent/tutor-chat', headers=headers or self.headers, json=body)

    def counts(self):
        with closing(db.get_connection()) as conn:
            return tuple(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                         for table in ('tutor_conversations', 'tutor_messages', 'tutor_requests'))

    def test_exact_retry_survives_new_login_and_restores_sources(self):
        body = self.body(profile={'weak_points': ['链表']}, knowledge_sources=[{'filename': 'plan.md'}])
        first = self.post(body)
        self.assertEqual(first.status_code, 200, first.text)
        self.agent.return_value = {'answer': 'This new result must not be generated'}
        second = self.post(copy.deepcopy(body), headers=self.login('student1', '111111'))
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json(), first.json())
        self.agent.assert_called_once()
        self.assertEqual(self.counts(), (1, 2, 1))
        history = self.client.get(f"/api/tutor/history/{first.json()['conversation_id']}", headers=self.headers)
        self.assertEqual(history.status_code, 200)
        messages = history.json()['data']
        self.assertEqual([m['sender'] for m in messages], ['user', 'ai'])
        self.assertEqual(messages[1]['sources'], ANSWER['sources'])
        self.assertEqual(messages[1]['next_suggestions'], ANSWER['next_suggestions'])

    def test_request_id_conflicts_for_every_frozen_context_field(self):
        body = self.body()
        first = self.post(body).json()
        for changes in (
            {'question': '另一个问题'}, {'conversation_id': first['conversation_id']},
            {'student_id': '1'}, {'profile': {'changed': True}}, {'diagnosis': 'changed'},
            {'quiz_summary': {'score': 1}}, {'chat_history': [{'role': 'user', 'content': 'prior'}]},
            {'knowledge_sources': [{'filename': 'different.md'}]},
        ):
            with self.subTest(changes=changes):
                response = self.post({**body, **changes})
                self.assertEqual(response.status_code, 409, response.text)
        self.agent.assert_called_once()
        self.assertEqual(self.counts(), (1, 2, 1))

    def test_authentication_ownership_and_account_scoped_ids(self):
        body = self.body()
        self.assertEqual(self.client.post('/api/agent/tutor-chat', json=body).status_code, 401)
        self.assertEqual(self.post({**body, 'student_id': '2'}).status_code, 403)
        self.agent.assert_not_called()
        first = self.post(body).json()
        other = self.login('student2', '222222')
        self.assertEqual(self.post(self.body(conversation_id=first['conversation_id']), other).status_code, 403)
        self.assertEqual(self.client.get(f"/api/tutor/history/{first['conversation_id']}", headers=other).status_code, 403)
        second = self.post(body, other)
        self.assertEqual(second.status_code, 200, second.text)
        self.assertNotEqual(first['conversation_id'], second.json()['conversation_id'])
        self.assertEqual(self.agent.call_count, 2)
        self.assertEqual(self.counts(), (2, 4, 2))

    def test_model_failure_leaves_no_orphans_and_same_request_can_retry(self):
        body = self.body()
        self.agent.side_effect = RuntimeError('private model details')
        failed = self.post(body)
        self.assertEqual(failed.status_code, 500)
        self.assertNotIn('private model details', failed.text)
        self.assertEqual(self.counts(), (0, 0, 0))
        self.assertEqual(tutor_service._processing, set())
        self.agent.side_effect = None
        self.assertEqual(self.post(body).status_code, 200)
        self.assertEqual(self.counts(), (1, 2, 1))

    def test_empty_or_invalid_model_answers_are_not_saved(self):
        body = self.body()
        for result in ({}, {'answer': ''}, {'answer': ' \n\t'}, {'answer': None}, [], None):
            with self.subTest(result=result):
                self.agent.return_value = result
                self.assertEqual(self.post(body).status_code, 500)
                self.assertEqual(self.counts(), (0, 0, 0))
                self.assertEqual(tutor_service._processing, set())
        self.agent.return_value = ANSWER
        self.assertEqual(self.post(body).status_code, 200)

    def test_existing_conversation_is_unchanged_on_failure(self):
        first = self.post(self.body()).json()
        body = self.body(conversation_id=first['conversation_id'])
        self.agent.side_effect = RuntimeError('model offline')
        self.assertEqual(self.post(body).status_code, 500)
        self.assertEqual(self.counts(), (1, 2, 1))
        self.agent.side_effect = None
        response = self.post(body)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['conversation_id'], first['conversation_id'])
        self.assertEqual(self.counts(), (1, 4, 2))

    def test_message_and_cache_write_failures_roll_back_entire_turn(self):
        for table, condition in (('tutor_messages', "WHEN NEW.sender='ai'"), ('tutor_requests', '')):
            with self.subTest(table=table):
                before = self.counts()
                body = self.body()
                with closing(db.get_connection()) as conn, conn:
                    conn.execute(f"CREATE TRIGGER reject_tutor BEFORE INSERT ON {table} {condition} BEGIN SELECT RAISE(ABORT, 'test write failure'); END")
                self.assertEqual(self.post(body).status_code, 500)
                self.assertEqual(self.counts(), before)
                self.assertEqual(tutor_service._processing, set())
                with closing(db.get_connection()) as conn, conn:
                    conn.execute('DROP TRIGGER reject_tutor')
                self.assertEqual(self.post(body).status_code, 200)
                self.assertEqual(self.counts(), tuple(a + b for a, b in zip(before, (1, 2, 1))))

    def test_inflight_duplicate_returns_409_without_second_model_call(self):
        started, release = threading.Event(), threading.Event()

        def generate(**kwargs):
            started.set()
            if not release.wait(10):
                raise RuntimeError('test timeout')
            return copy.deepcopy(ANSWER)

        self.agent.side_effect = generate
        body = self.body()
        with ThreadPoolExecutor(max_workers=1) as pool:
            first = pool.submit(self.post, body)
            try:
                self.assertTrue(started.wait(5))
                duplicate = self.post(body)
                self.assertEqual(duplicate.status_code, 409, duplicate.text)
                self.assertEqual(self.counts(), (0, 0, 0))
                self.agent.assert_called_once()
            finally:
                release.set()
            completed = first.result(timeout=10)
        self.assertEqual(completed.status_code, 200, completed.text)
        self.assertEqual(self.post(body).json(), completed.json())
        self.assertEqual(tutor_service._processing, set())
        self.assertEqual(self.counts(), (1, 2, 1))

    def test_transaction_rechecks_cache_for_independent_workers(self):
        barrier = threading.Barrier(2)
        request = TutorChatRequest(**self.body())

        def generate(**kwargs):
            barrier.wait(timeout=5)
            return {**ANSWER, 'answer': str(uuid.uuid4())}

        # Each process owns its own in-memory guard; bypass only that guard here.
        with patch.object(tutor_service, '_request_slot', return_value=nullcontext()):
            with ThreadPoolExecutor(max_workers=2) as pool:
                workers = [pool.submit(tutor_service.tutor_chat_atomic, '1', request, generate) for _ in range(2)]
                responses = [worker.result(timeout=10) for worker in workers]
        self.assertEqual(responses[0], responses[1])
        self.assertEqual(self.counts(), (1, 2, 1))

    def test_model_runs_without_write_transaction_or_precreated_conversation(self):
        def generate(**kwargs):
            self.assertEqual(self.counts(), (0, 0, 0))
            with closing(db.get_connection()) as conn, conn:
                conn.execute('PRAGMA busy_timeout = 50')
                conn.execute("INSERT INTO learning_tasks(student_id,title) VALUES (1,'unrelated write')")
            kwargs['profile']['weak_points'].append('model-side change')
            return copy.deepcopy(ANSWER)

        self.agent.side_effect = generate
        body = self.body(profile={'weak_points': ['链表']})
        first = self.post(body)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(self.post(body).json(), first.json())
        self.agent.assert_called_once()

    def test_generator_receives_the_current_student_id(self):
        captured = {}

        def generate(**kwargs):
            captured.update(kwargs)
            return copy.deepcopy(ANSWER)

        self.agent.side_effect = generate
        self.assertEqual(self.post(self.body()).status_code, 200)
        self.assertEqual(captured['student_id'], '1')

    def test_legacy_requests_remain_compatible_and_uuid_is_validated(self):
        self.assertEqual(self.post(self.body(request_id='bad-id')).status_code, 422)
        self.agent.assert_not_called()
        first = self.post({'question': '链表'}).json()
        second = self.post({'question': '继续', 'conversation_id': first['conversation_id']})
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(self.counts(), (1, 4, 0))

    def test_additive_migration_preserves_old_messages(self):
        conversation_id = db.create_conversation('1', '旧会话')
        db.save_message(conversation_id, 'ai', '旧回答')
        with closing(db.get_connection()) as conn, conn:
            conn.execute('DROP TABLE tutor_requests')
            conn.execute('ALTER TABLE tutor_messages DROP COLUMN metadata_json')
        db.init_database()
        db.init_database()
        history = self.client.get(f'/api/tutor/history/{conversation_id}', headers=self.headers)
        self.assertEqual(history.status_code, 200)
        self.assertEqual(history.json()['data'][0]['message'], '旧回答')
        self.assertEqual(history.json()['data'][0]['sources'], [])
        self.assertEqual(self.post(self.body(conversation_id=conversation_id)).status_code, 200)


if __name__ == '__main__':
    unittest.main()
