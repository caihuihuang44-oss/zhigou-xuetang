import copy
import os
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import database as db


SNAPSHOT = {
    "profile": {"weak_points": ["链表"], "learning_goal": "复习"},
    "diagnosis": {"diagnosis": [{"knowledge_point": "链表", "priority": "高"}]},
    "plan": "# 完整学习路径\n第一天学习链表",
    "resources": {"doc": "讲解", "mindmap": "导图", "quiz": {"questions": [
        {"question": "测试题", "answer": "A", "options": ["A", "B"]}
    ]}, "code": "int main() {}", "reading": "拓展阅读"},
    "knowledge_sources": [{"filename": "链表.md", "chunk_id": "1", "preview": "来源"}],
    "verify": {"passed": True},
}


class PlanPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        db_patch = patch.object(db, "DB_PATH", Path(self.temp.name) / "plans.db")
        db_patch.start()
        self.addCleanup(db_patch.stop)
        demo_patch = patch.dict(os.environ, {'EDUAGENT_DEMO_MODE':'1'})
        demo_patch.start()
        self.addCleanup(demo_patch.stop)
        db.init_database()
        from backend.main import app
        self.client = TestClient(app)
        self.headers = self.login("student1", "111111")

    def login(self, username, password):
        result = self.client.post('/api/login', json={"username": username, "password": password})
        self.assertEqual(result.status_code, 200)
        return {"Authorization": "Bearer " + result.json()["access_token"]}

    def generate(self, message="复习链表"):
        with patch('backend.main.run_full_agent', return_value=copy.deepcopy(SNAPSHOT)):
            result = self.client.post('/api/agent/full-generate', headers=self.headers,
                                      json={"student_id": "1", "message": message})
        self.assertEqual(result.status_code, 200, result.text)
        return result.json()

    def test_animation_trace_checks_owner_topic_and_exports_matching_title(self):
        plan = self.generate()
        body = {'student_id': '1', 'plan_id': plan['plan_id'], 'topic': 'tree-inorder'}
        response = self.client.post('/api/resources/animation/trace', headers=self.headers, json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()['steps'][-1]['output'], list('DBEAC'))
        other_headers = self.login('student2', '222222')
        forbidden = self.client.post('/api/resources/animation/trace', headers=other_headers, json={**body, 'student_id': '2'})
        self.assertIn(forbidden.status_code, (403, 404))
        invalid = self.client.post('/api/resources/animation/trace', headers=self.headers, json={**body, 'topic': 'invalid'})
        self.assertEqual(invalid.status_code, 422)
        with patch('backend.main.generate_animation', return_value=Path(self.temp.name)/'trace.gif') as generate:
            exported = self.client.post('/api/resources/animation', headers=self.headers, json=body)
        self.assertEqual(exported.status_code, 200)
        self.assertEqual(exported.json()['title'], '二叉树中序遍历')
        self.assertEqual(generate.call_args.kwargs['topic'], 'tree-inorder')

    def test_stream_result_is_saved_and_save_failure_has_no_success(self):
        import json
        from backend.generation_progress import STAGES
        def agent(message, on_progress):
            for key, _ in STAGES[:-1]:
                on_progress(key, 'running')
                on_progress(key, 'done')
            return copy.deepcopy(SNAPSHOT)
        headers = {**self.headers, 'Accept': 'application/x-ndjson'}
        with patch('backend.main.run_full_agent', side_effect=agent):
            response = self.client.post('/api/agent/full-generate', headers=headers, json={'student_id': '1', 'message': '复习链表'})
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual(events[-1]['type'], 'result')
        saved_id = events[-1]['payload']['plan_id']
        self.assertEqual(self.client.get(f'/api/plans/{saved_id}', headers=self.headers).status_code, 200)
        with patch('backend.main.run_full_agent', side_effect=agent), patch('backend.main.save_learning_plan', side_effect=RuntimeError('private')), self.assertLogs(level='ERROR'):
            response = self.client.post('/api/agent/full-generate', headers=headers, json={'student_id': '1', 'message': '复习链表'})
        events = [json.loads(line) for line in response.text.splitlines()]
        self.assertEqual(events[-1]['type'], 'error')
        self.assertNotIn('private', response.text)
        self.assertFalse(any(e.get('percent') == 100 or e['type'] == 'result' for e in events))

    def test_profile_evolution_restores_after_login_and_is_account_scoped(self):
        plan = self.generate()
        body = {'plan_id': plan['plan_id'], 'submission_id': str(uuid.uuid4()),
                'answers': [{'question_index': 0, 'answer': 'B'}]}
        first = self.client.post('/api/quiz/submit', headers=self.headers, json=body)
        self.assertEqual(first.status_code, 200)
        self.client.post('/api/quiz/submit', headers=self.headers, json=body)
        headers = self.login('student1', '111111')
        data = self.client.get('/api/student/1', headers=headers).json()['profile_evolution']
        self.assertEqual(data['version'], 1)
        self.assertEqual(data['topics'][0]['latest']['score'], 0)
        body['submission_id'] = str(uuid.uuid4())
        body['answers'][0]['answer'] = 'A'
        self.client.post('/api/quiz/submit', headers=headers, json=body)
        data = self.client.get('/api/student/1', headers=headers).json()['profile_evolution']
        self.assertEqual(data['version'], 2)
        self.assertEqual(data['topics'][0]['delta'], 100)
        self.assertEqual(data['review_points'], [])
        other = self.login('student2', '222222')
        self.assertEqual(self.client.get('/api/student/2', headers=other).json()['profile_evolution']['version'], 0)
        self.assertEqual(self.client.get('/api/student/1', headers=other).status_code, 403)

    def test_complete_snapshot_survives_new_login_and_database_connection(self):
        created = self.generate()
        headers = self.login("student1", "111111")
        restored = self.client.get('/api/student/1', headers=headers).json()
        self.assertEqual(restored['latest_plan']['data'], created['data'])
        self.assertEqual(restored['latest_plan']['id'], created['plan_id'])
        self.assertEqual(restored['plans'][0]['title'], '复习链表')
        self.assertEqual(restored['profile'], SNAPSHOT['profile'])

    def test_reflection_cannot_replace_full_plan_and_older_plans_can_be_opened(self):
        first = self.generate('第一份方案')
        second = self.generate('第二份方案')
        response = self.client.post('/api/quiz/submit', headers=self.headers,
            json={'plan_id':second['plan_id'], 'submission_id':str(uuid.uuid4()), 'answers':[]})
        self.assertEqual(response.status_code, 200)
        restored = self.client.get('/api/student/1', headers=self.headers).json()
        self.assertEqual(restored['latest_plan']['id'], second['plan_id'])
        self.assertEqual(restored['latest_plan']['data'], second['data'])
        self.assertIn('latest_assessment', restored['profile'])
        old = self.client.get(f"/api/plans/{first['plan_id']}", headers=self.headers)
        self.assertEqual(old.json()['plan']['data'], first['data'])

    def test_plan_access_and_progress_cannot_cross_accounts(self):
        created = self.generate()
        other = self.login('student2', '222222')
        url = f"/api/plans/{created['plan_id']}"
        self.assertEqual(self.client.get(url).status_code, 401)
        self.assertEqual(self.client.get(url, headers=other).status_code, 404)
        response = self.client.post('/api/progress', headers=other,
            json={"student_id":"2", "plan_id":created['plan_id'], "resource_name":"quiz", "completed":1})
        self.assertEqual(response.status_code, 404)
        self.assertIsNone(self.client.get('/api/student/2', headers=other).json()['latest_plan'])

    def test_progress_and_artifacts_are_associated_with_their_plan(self):
        first, second = self.generate(), self.generate()
        for plan, completed in [(first, 1), (second, 0)]:
            response = self.client.post('/api/progress', headers=self.headers, json={
                "student_id":"1", "plan_id":plan['plan_id'], "resource_name":"quiz", "completed":completed})
            self.assertEqual(response.status_code, 200)
        with patch('backend.main.generate_ppt', return_value=Path(self.temp.name)/'test.pptx'):
            response = self.client.post('/api/resources/ppt', headers=self.headers,
                json={"student_id":"1", "plan_id":first['plan_id'], "plan":"test"})
            self.assertEqual(response.status_code, 200)
        history = self.client.get('/api/student/1', headers=self.headers).json()
        self.assertEqual({r['plan_id']:r['completed'] for r in history['progress']},
                         {first['plan_id']:1, second['plan_id']:0})
        self.assertEqual(history['generated_resources'][0]['plan_id'], first['plan_id'])

    def test_failed_profile_write_rolls_back_the_snapshot(self):
        from backend.plan_service import save_learning_plan
        conn = db.get_connection()
        try:
            conn.execute("CREATE TRIGGER reject_profile BEFORE INSERT ON student_profile BEGIN SELECT RAISE(ABORT, 'test failure'); END")
            conn.commit()
            with self.assertRaises(Exception):
                save_learning_plan('1', 'test', SNAPSHOT)
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM learning_plans').fetchone()[0], 0)
        finally:
            conn.close()

    def test_repeated_initialization_keeps_old_paths_and_records(self):
        task = db.create_task('1', 'AI生成学习计划', '旧版路径')
        conn = db.get_connection()
        try:
            conn.execute('ALTER TABLE resource_progress DROP COLUMN plan_id')
            conn.execute('ALTER TABLE generated_resources DROP COLUMN plan_id')
            conn.execute("INSERT INTO resource_progress(student_id,resource_name,progress,completed) VALUES (1,'quiz',100,1)")
            conn.commit()
        finally:
            conn.close()
        db.init_database()
        db.init_database()
        history = self.client.get('/api/student/1', headers=self.headers).json()
        self.assertEqual(history['tasks'][0]['id'], task)
        self.assertEqual(history['progress'][0]['completed'], 1)
        self.assertIsNone(history['progress'][0]['plan_id'])
        self.assertIsNone(history['latest_plan'])


if __name__ == '__main__':
    unittest.main()
