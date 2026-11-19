"""Daily practice completion must use new, matching, owner-scoped evidence."""
import copy
import json
import os
import unittest
import uuid
from contextlib import closing
from unittest.mock import patch

from backend import database as db
from backend import test_practice as fixtures
from backend.plan_service import save_learning_plan


class DailyPracticeCompletionTests(unittest.TestCase):
    login = fixtures.PracticeTests.login
    wrong_attempt = fixtures.PracticeTests.wrong_attempt

    def setUp(self):
        # Keep the API fixture on its temporary database and avoid local secrets.
        dotenv_patch = patch('dotenv.load_dotenv', return_value=False)
        dotenv_patch.start()
        self.addCleanup(dotenv_patch.stop)
        env_patch = patch.dict(os.environ, {
            'LLM_API_KEY': 'daily-learning-test-key',
            'LLM_BASE_URL': 'http://127.0.0.1:1/v1',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)
        fixtures.PracticeTests.setUp(self)

    def today(self, headers=None):
        response = self.client.get('/api/learning/hub', headers=headers or self.headers)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()['today']

    def task(self, today, kind='practice'):
        return next(task for task in today['tasks'] if task['kind'] == kind)

    def start(self, attempt_id, index=0, headers=None):
        response = self.client.post('/api/practice/start', headers=headers or self.headers, json={
            'attempt_id': attempt_id, 'question_index': index, 'reason': '概念不清',
        })
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def submit(self, session, correct=False, headers=None):
        answer = fixtures.practice_answer(session['id'],correct)
        response = self.client.post('/api/quiz/submit', headers=headers or self.headers, json={
            'plan_id': session['plan_id'], 'practice_id': session['id'],
            'submission_id': str(uuid.uuid4()),
            'answers': [{'question_index': 0, 'answer': answer}],
        })
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['score'], int(correct))
        return response.json()

    def test_old_failure_does_not_complete_task_but_new_submission_does(self):
        _, attempt = self.wrong_attempt()
        old_result = self.submit(self.start(attempt))
        today = self.today()
        self.assertEqual(today['baseline'], old_result['attempt_id'])
        self.assertFalse(self.task(today)['done'])

        pending = self.start(attempt)
        self.assertFalse(self.task(self.today())['done'])
        result = self.submit(pending)
        self.assertGreater(result['attempt_id'], today['baseline'])
        self.assertTrue(self.task(self.today())['done'])
        restored_headers = self.login('student1', '111111')
        self.assertTrue(self.task(self.today(restored_headers))['done'])

    def test_session_started_before_task_counts_when_submitted_after_creation(self):
        _, attempt = self.wrong_attempt()
        pending = self.start(attempt)
        today = self.today()
        self.assertFalse(self.task(today)['done'])
        result = self.submit(pending, correct=True)
        self.assertGreater(result['attempt_id'], today['baseline'])
        self.assertTrue(self.task(self.today())['done'])

    def test_rebuild_requires_a_submission_after_its_new_baseline(self):
        _, attempt = self.wrong_attempt()
        self.today()
        result = self.submit(self.start(attempt))
        self.assertTrue(self.task(self.today())['done'])

        response = self.client.post('/api/learning/today/rebuild', headers=self.headers, json={})
        self.assertEqual(response.status_code, 200, response.text)
        rebuilt = response.json()
        self.assertEqual(rebuilt['baseline'], result['attempt_id'])
        self.assertFalse(self.task(rebuilt)['done'])
        self.assertFalse(self.task(self.today())['done'])
        self.submit(self.start(attempt))
        self.assertTrue(self.task(self.today())['done'])

    def test_new_day_does_not_reuse_yesterdays_failed_completion(self):
        _, attempt = self.wrong_attempt()
        with patch('backend.daily_learning.today_key', return_value='2040-01-01'):
            self.today()
            result = self.submit(self.start(attempt))
            self.assertTrue(self.task(self.today())['done'])
        with patch('backend.daily_learning.today_key', return_value='2040-01-02'):
            today = self.today()
            self.assertEqual(today['day'], '2040-01-02')
            self.assertEqual(today['baseline'], result['attempt_id'])
            self.assertFalse(self.task(today)['done'])
            self.submit(self.start(attempt))
            self.assertTrue(self.task(self.today())['done'])
        with patch('backend.daily_learning.today_key', return_value='2040-01-01'):
            self.assertTrue(self.task(self.today())['done'])

    def test_legacy_false_completion_is_repaired_without_losing_other_progress(self):
        from backend.prediction_service import prediction_spec

        _, attempt = self.wrong_attempt()
        self.submit(self.start(attempt))
        today = self.today()
        response = self.client.post('/api/learning/today/explanation', headers=self.headers, json={})
        self.assertEqual(response.status_code, 200, response.text)
        topic = self.task(today, 'animation')['topic']
        prediction = prediction_spec(topic)
        response = self.client.post('/api/animation/predict', headers=self.headers, json={
            'topic': topic, 'checkpoint': prediction['id'], 'answer': prediction['correct_answer'],
            'submission_id': str(uuid.uuid4()),
        })
        self.assertEqual(response.status_code, 200, response.text)
        today = self.today()
        self.assertTrue(self.task(today, 'animation')['done'])
        self.task(today)['done'] = True
        with closing(db.get_connection()) as conn, conn:
            conn.execute('UPDATE daily_learning SET data_json=? WHERE student_id=? AND day=?',
                         (json.dumps(today), '1', today['day']))

        repaired = self.today()
        self.assertFalse(self.task(repaired)['done'])
        self.assertTrue(self.task(repaired, 'explain')['done'])
        self.assertTrue(self.task(repaired, 'animation')['done'])
        with closing(db.get_connection()) as conn:
            stored = json.loads(conn.execute(
                'SELECT data_json FROM daily_learning WHERE student_id=? AND day=?',
                ('1', today['day']),
            ).fetchone()[0])
        self.assertEqual(stored, repaired)
        self.submit(self.start(attempt))
        self.assertTrue(self.task(self.today())['done'])
        self.assertTrue(self.task(self.today(), 'explain')['done'])

    def test_new_results_must_match_both_source_attempt_and_question_index(self):
        snapshot = copy.deepcopy(fixtures.fixtures.SNAPSHOT)
        question = snapshot['resources']['quiz']['questions'][0]
        question['knowledge_point'] = '链表插入删除'
        snapshot['resources']['quiz']['questions'].append(copy.deepcopy(question))
        plan = save_learning_plan('1', '两个错题', snapshot)
        response = self.client.post('/api/quiz/submit', headers=self.headers, json={
            'plan_id': plan, 'submission_id': str(uuid.uuid4()),
            'answers': [{'question_index': 0, 'answer': 'B'}, {'question_index': 1, 'answer': 'B'}],
        })
        self.assertEqual(response.status_code, 200, response.text)
        attempt = response.json()['attempt_id']
        today = self.today()
        self.assertEqual(self.task(today)['index'], 0)

        self.submit(self.start(attempt, index=1))
        self.assertFalse(self.task(self.today())['done'])
        _, another_attempt = self.wrong_attempt()
        self.submit(self.start(another_attempt))
        self.assertFalse(self.task(self.today())['done'])
        self.submit(self.start(attempt))
        self.assertTrue(self.task(self.today())['done'])

    def test_other_account_activity_cannot_complete_or_repair_this_accounts_task(self):
        _, attempt = self.wrong_attempt()
        first_today = self.today()
        other = self.login('student2', '222222')
        snapshot = copy.deepcopy(fixtures.fixtures.SNAPSHOT)
        snapshot['resources']['quiz']['questions'][0]['knowledge_point'] = '链表插入删除'
        plan = save_learning_plan('2', '另一位同学', snapshot)
        response = self.client.post('/api/quiz/submit', headers=other, json={
            'plan_id': plan, 'submission_id': str(uuid.uuid4()),
            'answers': [{'question_index': 0, 'answer': 'B'}],
        })
        self.assertEqual(response.status_code, 200, response.text)
        other_attempt = response.json()['attempt_id']
        self.assertFalse(self.task(self.today(other))['done'])
        self.submit(self.start(other_attempt, headers=other), headers=other)
        self.assertTrue(self.task(self.today(other))['done'])
        self.assertEqual(self.today(), first_today)
        forbidden = self.client.post('/api/practice/start', headers=other, json={
            'attempt_id': attempt, 'question_index': 0, 'reason': '概念不清',
        })
        self.assertEqual(forbidden.status_code, 404)
        self.submit(self.start(attempt))
        self.assertTrue(self.task(self.today())['done'])
        self.assertTrue(self.task(self.today(other))['done'])


if __name__ == '__main__':
    unittest.main()
