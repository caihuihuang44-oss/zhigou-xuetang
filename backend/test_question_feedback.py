import json
import unittest
import uuid
from contextlib import closing
from backend import test_practice as fixtures
from backend.database import get_connection


class QuestionFeedbackTests(unittest.TestCase):
    setUp = fixtures.PracticeTests.setUp
    login = fixtures.PracticeTests.login
    wrong_attempt = fixtures.PracticeTests.wrong_attempt

    def report(self, plan, **values):
        body = {'plan_id':plan, 'question_index':0, 'category':'答案有疑问', **values}
        return self.client.post('/api/questions/feedback', headers=self.headers, json=body)

    def test_exclusion_restore_and_original_records(self):
        plan, attempt = self.wrong_attempt()
        with closing(get_connection()) as conn:
            original = conn.execute('SELECT result_json FROM quiz_attempts WHERE id=?',(attempt,)).fetchone()[0]
        self.assertEqual(self.report(plan).status_code, 200)
        self.assertEqual(self.report(plan, note='请核对条件').status_code, 200)
        history = self.client.get('/api/student/1',headers=self.headers).json()
        self.assertEqual(len(history['question_feedback']),1)
        masked = json.loads(history['quiz_history'][0]['result_json'])
        self.assertEqual(masked['total_score'],0)
        self.assertIsNone(masked['score_percent'])
        self.assertTrue(masked['answers'][0]['review_pending'])
        self.assertEqual(masked['wrong_points'],[])
        self.assertEqual(history['profile_evolution']['review_points'],[])
        self.assertIsNone(history['profile_evolution']['latest']['score'])
        old_endpoint = self.client.get('/api/quiz/history/1',headers=self.headers).json()['data']
        self.assertEqual(old_endpoint[0]['total_score'],0)
        hub=self.client.get('/api/learning/hub',headers=self.headers).json()
        self.assertEqual(hub['wrong'],[])
        started=self.client.post('/api/practice/start',headers=self.headers,json={
            'attempt_id':attempt,'question_index':0,'reason':'不确定'})
        self.assertEqual(started.status_code,409)
        with closing(get_connection()) as conn:
            self.assertEqual(conn.execute('SELECT result_json FROM quiz_attempts WHERE id=?',(attempt,)).fetchone()[0],original)
        self.assertEqual(self.report(plan,status='withdrawn').status_code,200)
        restored=self.client.get('/api/student/1',headers=self.headers).json()
        self.assertEqual(restored['question_feedback'],[])
        self.assertEqual(restored['quiz_history'][0]['total_score'],1)
        self.assertEqual(restored['profile_evolution']['review_points'],['链表插入删除'])
        self.assertEqual(len(self.client.get('/api/learning/hub',headers=self.headers).json()['wrong']),1)

    def test_validation_and_account_ownership(self):
        plan, _ = self.wrong_attempt()
        other = self.login('student2','222222')
        body={'plan_id':plan,'question_index':0,'category':'答案有疑问'}
        self.assertEqual(self.client.post('/api/questions/feedback',headers=other,json=body).status_code,404)
        self.assertEqual(self.client.post('/api/questions/feedback',json=body).status_code,401)
        for values in [{'question_index':-1},{'question_index':1},{'question_index':True},
                       {'category':'任意值'},{'note':'x'*1001},{'status':'verified'}]:
            self.assertEqual(self.report(plan,**values).status_code,422,values)
        self.assertEqual(self.report(plan,practice_id=9999).status_code,404)
        self.assertEqual(self.report(plan).status_code,200)
        self.assertEqual(self.client.get('/api/student/2',headers=other).json()['question_feedback'],[])

    def test_practice_feedback_scope_and_repeated_submission(self):
        plan, attempt = self.wrong_attempt()
        session=self.client.post('/api/practice/start',headers=self.headers,json={
            'attempt_id':attempt,'question_index':0,'reason':'概念不清'}).json()
        self.assertEqual(self.report(plan,practice_id=session['id']).status_code,200)
        body={'plan_id':plan,'practice_id':session['id'],'submission_id':str(uuid.uuid4()),
              'answers':[{'question_index':0,'answer':fixtures.practice_answer(session['id'])}]}
        submitted=self.client.post('/api/quiz/submit',headers=self.headers,json=body)
        self.assertEqual(submitted.status_code,200,submitted.text)
        self.assertEqual(submitted.json()['total_score'],0)
        self.assertEqual(self.client.post('/api/quiz/submit',headers=self.headers,json=body).json(),submitted.json())
        hub=self.client.get('/api/learning/hub',headers=self.headers).json()
        self.assertEqual(len(hub['wrong']),1)
        self.assertEqual(hub['sessions'][0]['result']['total_score'],0)
        self.report(plan,practice_id=session['id'],status='withdrawn')
        restored=self.client.post('/api/quiz/submit',headers=self.headers,json=body).json()
        self.assertEqual(restored['score'],1)
        self.assertEqual(restored['attempt_id'],submitted.json()['attempt_id'])
