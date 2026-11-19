"""Daily coding completion uses a new, saved, matching and owner-scoped submission."""
import copy
import json
import os
import unittest
import uuid
from contextlib import closing
from unittest.mock import patch

from backend import database as db
from backend import test_plans as fixtures
from backend.daily_learning import _coding_topic
from backend.plan_service import save_learning_plan


class DailyProgrammingTests(unittest.TestCase):
    login = fixtures.PlanPersistenceTests.login

    def setUp(self):
        for setting in (patch('dotenv.load_dotenv', return_value=False), patch.dict(os.environ, {
            'LLM_API_KEY': 'daily-programming-test-key', 'LLM_BASE_URL': 'http://127.0.0.1:1/v1',
        })):
            setting.start()
            self.addCleanup(setting.stop)
        fixtures.PlanPersistenceTests.setUp(self)

    def plan(self, weak=None, programming=False, student='1'):
        snapshot = copy.deepcopy(fixtures.SNAPSHOT)
        snapshot['profile']['weak_points'] = weak or []
        if programming:
            snapshot['resources']['quiz']['questions'].append({
                'type': '编程题', 'question': '实现空树判断', 'knowledge_point': '二叉树判空',
                'answer': 'int empty(void *root) { return root == 0; }',
            })
        return save_learning_plan(student, '今日编程测试', snapshot)

    def today(self, headers=None, rebuild=False):
        if rebuild:
            response = self.client.post('/api/learning/today/rebuild', headers=headers or self.headers, json={})
        else:
            response = self.client.get('/api/learning/hub', headers=headers or self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json() if rebuild else response.json()['today']

    def coding(self, today):
        return next(task for task in today['tasks'] if task['kind'] == 'programming')

    def body(self, question_id):
        return {'question_id': question_id, 'code': 'int f(void) { return 0; }',
                'submission_id': str(uuid.uuid4())}

    def submit(self, body, headers=None):
        response = self.client.post('/api/programming/submit', headers=headers or self.headers, json=body)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def feedback(self, plan, status='pending'):
        response = self.client.post('/api/questions/feedback', headers=self.headers, json={
            'plan_id': plan, 'question_index': 1, 'category': '答案有疑问', 'status': status,
        })
        self.assertEqual(response.status_code, 200, response.text)

    def test_weak_topic_mappings_and_owned_plan_fallback(self):
        for point, expected in [('单链表插入', 'builtin:list-insert'), ('单链表删除', 'builtin:list-delete'),
                                ('二叉树后序遍历', 'builtin:tree-postorder'), ('冒泡排序', 'builtin:bubble-sort')]:
            with self.subTest(point=point):
                self.assertEqual(_coding_topic(point), expected)
        for point in ['快速排序', '二叉树中序遍历', '循环链表删除', '双向链表插入']:
            self.assertIsNone(_coding_topic(point))
        self.plan(['单链表删除'], programming=True)
        self.assertEqual(self.coding(self.today())['question_id'], 'builtin:list-delete')
        own = self.plan(programming=True)
        self.plan(programming=True, student='2')
        task = self.coding(self.today(rebuild=True))
        self.assertEqual(task['question_id'], f'plan:{own}:1')
        self.assertEqual(task['plan_id'], own)
        self.assertEqual(task['question_index'], 1)

    def test_initial_account_waits_for_plan_then_adds_once(self):
        initial = self.today()
        self.assertEqual([task['kind'] for task in initial['tasks']], ['generate'])
        self.plan(['链表插入'])
        added = self.today()
        self.assertEqual([task['kind'] for task in added['tasks']], ['generate', 'programming'])
        self.assertTrue(added['tasks'][0]['done'])
        self.assertEqual(added['programming_version'], 1)
        self.assertFalse(self.coding(added)['done'])
        self.assertEqual(self.today(), added)

    def test_old_code_clicks_and_ai_review_do_not_complete_but_new_saved_code_does(self):
        self.plan(['链表插入'])
        with closing(db.get_connection()) as conn:
            evidence = {table: [dict(row) for row in conn.execute('SELECT * FROM ' + table)]
                        for table in ['quiz_attempts', 'quiz_answers', 'student_profile', 'learning_tasks']}
        body = self.body('builtin:list-insert')
        old = self.submit(body)
        today = self.today()
        task = self.coding(today)
        self.assertEqual(task['coding_baseline'], old['id'])
        self.assertFalse(task['done'])
        self.assertEqual(self.client.get('/api/programming/questions', headers=self.headers).status_code, 200)
        with patch('backend.programming_service.call_review_model', return_value='静态分析建议，未编译运行。'):
            reviewed = self.client.post(f"/api/programming/attempts/{old['id']}/review", headers=self.headers, json={})
        self.assertEqual(reviewed.status_code, 200, reviewed.text)
        self.assertFalse(self.coding(self.today())['done'])
        self.assertEqual(self.submit(body)['id'], old['id'])
        self.assertFalse(self.coding(self.today())['done'])
        new_body = self.body(task['question_id'])
        new = self.submit(new_body)
        self.assertEqual(self.submit(new_body)['id'], new['id'])
        completed = self.today()
        self.assertTrue(self.coding(completed)['done'])
        self.assertEqual(self.coding(completed)['attempt_id'], new['id'])
        self.assertEqual(len([item for item in completed['tasks'] if item['kind'] == 'programming']), 1)
        restored_headers = self.login('student1', '111111')
        self.assertEqual(self.today(restored_headers), completed)
        with closing(db.get_connection()) as conn:
            for table, records in evidence.items():
                self.assertEqual([dict(row) for row in conn.execute('SELECT * FROM ' + table)], records, table)
            stored = json.loads(conn.execute('SELECT data_json FROM daily_learning WHERE student_id=? AND day=?',
                                            ('1', completed['day'])).fetchone()[0])
        self.assertEqual(stored, completed)

    def test_other_question_and_other_account_do_not_count(self):
        self.plan(['链表插入'])
        today = self.today()
        other = self.login('student2', '222222')
        self.submit(self.body(self.coding(today)['question_id']), headers=other)
        self.submit(self.body('builtin:list-delete'))
        self.assertEqual(self.today(), today)
        correct = self.submit(self.body(self.coding(today)['question_id']))
        self.assertEqual(self.coding(self.today())['attempt_id'], correct['id'])

    def test_rebuild_and_new_day_require_fresh_saved_evidence(self):
        self.plan(['链表插入'])
        with patch('backend.daily_learning.today_key', return_value='2040-03-01'):
            task = self.coding(self.today())
            old = self.submit(self.body(task['question_id']))
            self.assertTrue(self.coding(self.today())['done'])
            rebuilt = self.coding(self.today(rebuild=True))
            self.assertFalse(rebuilt['done'])
            self.assertEqual(rebuilt['coding_baseline'], old['id'])
            saved = self.submit(self.body(rebuilt['question_id']))
            self.assertTrue(self.coding(self.today())['done'])
        with patch('backend.daily_learning.today_key', return_value='2040-03-02'):
            tomorrow = self.coding(self.today())
            self.assertFalse(tomorrow['done'])
            self.assertEqual(tomorrow['coding_baseline'], saved['id'])
            self.submit(self.body(tomorrow['question_id']))
            self.assertTrue(self.coding(self.today())['done'])

    def test_legacy_extension_preserves_existing_tasks_and_completion(self):
        from backend.test_practice import PracticeTests
        PracticeTests.wrong_attempt(self)
        today = self.today()
        legacy = copy.deepcopy(today)
        legacy.pop('programming_version')
        legacy['tasks'] = [task for task in legacy['tasks'] if task['kind'] != 'programming']
        legacy['tasks'][0]['done'] = True
        with closing(db.get_connection()) as conn, conn:
            conn.execute('UPDATE daily_learning SET data_json=? WHERE student_id=? AND day=?',
                         (json.dumps(legacy), '1', legacy['day']))
        restored = self.today()
        self.assertEqual(restored['tasks'][:-1], legacy['tasks'])
        self.assertEqual(restored['tasks'][-1]['kind'], 'programming')
        self.assertEqual(self.today(), restored)

    def test_pending_source_blocks_completion_until_withdrawn_and_preserves_completed_work(self):
        plan = self.plan(programming=True)
        task = self.coding(self.today())
        saved = self.submit(self.body(task['question_id']))
        self.feedback(plan)
        blocked = self.coding(self.today())
        self.assertTrue(blocked['blocked'])
        self.assertTrue(blocked['blocked_reason'])
        self.assertFalse(blocked['done'])
        self.feedback(plan, 'withdrawn')
        completed = self.coding(self.today())
        self.assertFalse(completed['blocked'])
        self.assertTrue(completed['done'])
        self.assertEqual(completed['attempt_id'], saved['id'])
        self.feedback(plan)
        self.assertEqual(self.coding(self.today()), completed)

    def test_pending_plan_question_is_not_chosen_and_daily_rotation_is_stable(self):
        plan = self.plan(programming=True)
        self.feedback(plan)
        with patch('backend.daily_learning.today_key', return_value='2040-03-01'):
            first = self.coding(self.today())
            self.assertTrue(first['question_id'].startswith('builtin:'))
            self.assertEqual(self.coding(self.today(rebuild=True))['question_id'], first['question_id'])
        with patch('backend.daily_learning.today_key', return_value='2040-03-02'):
            second = self.coding(self.today())
            self.assertNotEqual(second['question_id'], first['question_id'])

    def test_saved_coding_history_can_start_daily_coding_without_a_plan(self):
        self.assertEqual([task['kind'] for task in self.today()['tasks']], ['generate'])
        saved = self.submit(self.body('builtin:list-insert'))
        task = self.coding(self.today())
        self.assertEqual(task['coding_baseline'], saved['id'])
        self.assertFalse(task['done'])


if __name__ == '__main__':
    unittest.main()
