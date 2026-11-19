"""Per-question coding history stays complete, private, and stable across updates."""
import copy
import json
import os
import unittest
import uuid
from contextlib import closing
from unittest.mock import patch

from backend import test_plans as fixtures
from backend.database import get_connection
from backend.plan_service import save_learning_plan
from backend.programming_service import submit_programming


class ProgrammingHistoryTests(unittest.TestCase):
    login = fixtures.PlanPersistenceTests.login

    def setUp(self):
        for setting in (
            patch('dotenv.load_dotenv', return_value=False),
            patch.dict(os.environ, {
                'PYTHON_DOTENV_DISABLED': '1',
                'LLM_API_KEY': 'isolated-test-key',
                'LLM_BASE_URL': 'http://127.0.0.1:1/v1',
            }),
            patch('backend.programming_service.call_review_model',
                  side_effect=AssertionError('History must never call the model')),
        ):
            setting.start()
            self.addCleanup(setting.stop)
        fixtures.PlanPersistenceTests.setUp(self)

    def save(self, question_id='builtin:list-insert', student_id='1', number=0):
        return submit_programming(student_id, question_id,
                                  f'int value(void) {{ return {number}; }}\n', str(uuid.uuid4()))

    def page(self, question_id='builtin:list-insert', headers=None, **params):
        return self.client.get('/api/programming/attempts', headers=headers or self.headers,
                               params={'question_id': question_id, **params})

    def plan(self):
        snapshot = copy.deepcopy(fixtures.SNAPSHOT)
        snapshot['resources']['quiz']['questions'].extend([
            {'type': '编程题', 'question': '判断空树', 'answer': 'return root == 0;',
             'analysis': '检查空指针', 'knowledge_point': '二叉树'},
            {'type': '编程题', 'question': '计算树的高度', 'answer': 'return height(root);',
             'knowledge_point': '二叉树'},
        ])
        return save_learning_plan('1', '编程历史测试', snapshot)

    def test_other_questions_and_accounts_do_not_hide_older_versions(self):
        own = [self.save(number=i) for i in range(3)]
        for i in range(55):
            self.save('builtin:bubble-sort', number=i)
        for i in range(4):
            self.save(student_id='2', number=i)

        legacy = self.client.get('/api/programming/attempts', headers=self.headers).json()['attempts']
        self.assertEqual(len(legacy), 50)
        self.assertTrue(all(item['question_id'] == 'builtin:bubble-sort' for item in legacy))
        response = self.page()
        self.assertEqual(response.status_code, 200, response.text)
        page = response.json()
        self.assertEqual(page['total'], 3)
        self.assertFalse(page['has_more'])
        self.assertIsNone(page['next_before_id'])
        self.assertEqual([item['id'] for item in page['attempts']], [item['id'] for item in reversed(own)])
        self.assertEqual([item['version'] for item in page['attempts']], [3, 2, 1])
        self.save(number=3)
        restored = self.client.get(f"/api/programming/attempts/{own[0]['id']}", headers=self.headers)
        self.assertEqual(restored.json(), own[0])

    def test_cursor_keeps_all_old_versions_once_when_new_submissions_arrive(self):
        original = [self.save(number=i) for i in range(23)]
        page = self.page(page_size=7).json()
        self.assertEqual(page['total'], 23)
        seen = list(page['attempts'])
        newest = self.save(number=23)
        self.save('builtin:bubble-sort')
        self.save(student_id='2')
        while page['has_more']:
            self.assertEqual(page['next_before_id'], page['attempts'][-1]['id'])
            page = self.page(page_size=7, before_id=page['next_before_id']).json()
            self.assertEqual(page['total'], 24)
            seen.extend(page['attempts'])
        self.assertIsNone(page['next_before_id'])
        self.assertEqual([item['id'] for item in seen], [item['id'] for item in reversed(original)])
        self.assertEqual([item['version'] for item in seen], list(range(23, 0, -1)))
        self.assertEqual(len({item['id'] for item in seen}), 23)
        self.assertEqual(self.page(page_size=1).json()['attempts'][0]['id'], newest['id'])
        exhausted = self.page(before_id=original[0]['id']).json()
        self.assertEqual(exhausted['attempts'], [])
        self.assertEqual(exhausted['total'], 24)
        self.assertFalse(exhausted['has_more'])
        self.assertIsNone(exhausted['next_before_id'])

    def test_history_and_single_attempt_enforce_ownership_and_safe_ids(self):
        plan = self.plan()
        question_id = f'plan:{plan}:1'
        own = self.save(question_id)
        other = self.login('student2', '222222')
        own_builtin = self.save()
        other_builtin = self.save(student_id='2')
        self.assertEqual(self.page(question_id, headers=other).status_code, 404)
        self.assertEqual(self.page(f'plan:{plan}:2', headers=other).status_code, 404)
        self.assertEqual(self.page(headers=other).json()['attempts'], [other_builtin])
        self.assertEqual(other_builtin['version'], 1)
        self.assertEqual(own_builtin['version'], 1)
        for identifier in [own['id'], own_builtin['id'], 0, -1, 9223372036854775808]:
            response = self.client.get(f'/api/programming/attempts/{identifier}', headers=other)
            self.assertEqual(response.status_code, 404, response.text)
        self.assertEqual(self.page('plan:9223372036854775808:0').status_code, 404)
        self.assertEqual(self.page('builtin:missing').status_code, 404)
        self.assertEqual(self.client.get('/api/programming/attempts',
                                        params={'question_id': question_id}).status_code, 401)
        self.assertEqual(self.client.get(f"/api/programming/attempts/{own['id']}").status_code, 401)

    def test_pending_feedback_keeps_saved_and_empty_history_readable(self):
        plan = self.plan()
        question_id = f'plan:{plan}:1'
        own = self.save(question_id)
        for index in [1, 2]:
            response = self.client.post('/api/questions/feedback', headers=self.headers,
                json={'plan_id': plan, 'question_index': index, 'category': '答案有疑问'})
            self.assertEqual(response.status_code, 200, response.text)
        history = self.page(question_id)
        self.assertEqual(history.status_code, 200, history.text)
        item = history.json()['attempts'][0]
        self.assertEqual(item['code'], own['code'])
        self.assertTrue(item['feedback_pending'])
        self.assertTrue(item['question']['feedback_pending'])
        single = self.client.get(f"/api/programming/attempts/{own['id']}", headers=self.headers)
        self.assertEqual(single.json(), item)
        empty = self.page(f'plan:{plan}:2')
        self.assertEqual(empty.status_code, 200, empty.text)
        self.assertEqual(empty.json()['attempts'], [])
        self.assertEqual(empty.json()['total'], 0)

    def test_saved_snapshot_survives_source_question_changing_type(self):
        plan = self.plan()
        question_id = f'plan:{plan}:1'
        saved = self.save(question_id)
        with closing(get_connection()) as conn, conn:
            snapshot = json.loads(conn.execute('SELECT result_json FROM learning_plans WHERE id=?',
                                               (plan,)).fetchone()[0])
            snapshot['resources']['quiz']['questions'][1] = {
                'type': '选择题', 'question': '完全不同的新题', 'answer': 'B', 'options': ['A', 'B']}
            conn.execute('UPDATE learning_plans SET result_json=? WHERE id=?', (json.dumps(snapshot), plan))
        response = self.page(question_id)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['attempts'], [saved])
        single = self.client.get(f"/api/programming/attempts/{saved['id']}", headers=self.headers)
        self.assertEqual(single.json(), saved)

    def test_query_boundaries_are_rejected_without_database_overflow(self):
        for params in [
            {'before_id': 0}, {'before_id': -1}, {'before_id': 9223372036854775808},
            {'before_id': 'not-a-number'}, {'page_size': 0}, {'page_size': 51},
            {'page_size': 'not-a-number'}, {'question_id': ''}, {'question_id': 'x' * 101},
        ]:
            with self.subTest(params=params):
                response = self.client.get('/api/programming/attempts', headers=self.headers,
                    params={'question_id': 'builtin:list-insert', **params})
                self.assertEqual(response.status_code, 422, response.text)
        for page_size in [1, 50]:
            response = self.page(page_size=page_size, before_id=9223372036854775807)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['attempts'], [])
        self.assertEqual(self.client.get('/api/programming/attempts/not-a-number',
                                        headers=self.headers).status_code, 422)


if __name__ == '__main__':
    unittest.main()
