import json
import os
import unittest
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone
from unittest.mock import patch
from backend import test_practice as fixtures
from backend.database import get_connection, init_database


class ReviewIntegrationTests(unittest.TestCase):
    login=fixtures.PracticeTests.login
    wrong_attempt=fixtures.PracticeTests.wrong_attempt

    def setUp(self):
        dotenv_patch=patch('dotenv.load_dotenv',return_value=False)
        dotenv_patch.start()
        self.addCleanup(dotenv_patch.stop)
        env_patch=patch.dict(os.environ,{
            'LLM_API_KEY':'review-integration-test-key',
            'LLM_BASE_URL':'http://127.0.0.1:1/v1',
        })
        env_patch.start()
        self.addCleanup(env_patch.stop)
        fixtures.PracticeTests.setUp(self)

    def start(self,reason='不确定'):
        plan,attempt=self.wrong_attempt()
        response=self.client.post('/api/practice/start',headers=self.headers,json={
            'attempt_id':attempt,'question_index':0,'reason':reason})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def submit(self,session,correct=True,submission_id=None):
        return self.client.post('/api/quiz/submit',headers=self.headers,json={
            'plan_id':session['plan_id'],'practice_id':session['id'],'submission_id':submission_id or str(uuid.uuid4()),
            'answers':[{'question_index':0,'answer':fixtures.practice_answer(session['id'],correct)}]})

    def make_due(self):
        session=self.start()
        self.assertEqual(self.submit(session).status_code,200)
        with closing(get_connection()) as conn, conn:
            conn.execute('UPDATE practice_sessions SET completed_at=? WHERE id=?',
                ((datetime.now(timezone.utc)-timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S'),session['id']))
        return session

    def hub(self):
        response=self.client.get('/api/learning/hub',headers=self.headers)
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def review(self,session,headers=None):
        return self.client.post('/api/reviews/start',headers=headers or self.headers,json={
            'plan_id':session['plan_id'],'question_index':0})

    def another_practice(self,session):
        response=self.client.post('/api/practice/start',headers=self.headers,json={
            'attempt_id':session['source_attempt_id'],'question_index':0,'reason':'粗心'})
        self.assertEqual(response.status_code,200,response.text)
        return response.json()

    def assert_review_rejected_without_new_evidence(self,review):
        with closing(get_connection()) as conn:
            before=conn.execute('SELECT COUNT(*) FROM quiz_attempts').fetchone()[0]
        response=self.client.post(f"/api/practice/{review['id']}/hint",headers=self.headers,json={'level':1})
        self.assertEqual(response.status_code,409,response.text)
        submitted=self.submit(review)
        self.assertEqual(submitted.status_code,409,submitted.text)
        with closing(get_connection()) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM quiz_attempts').fetchone()[0],before)
            saved=conn.execute('SELECT hint_level,result_json,completed_at FROM practice_sessions WHERE id=?',
                (review['id'],)).fetchone()
        self.assertEqual(saved['hint_level'],0)
        self.assertIsNone(saved['result_json'])
        self.assertIsNone(saved['completed_at'])

    def test_causes_change_saved_questions_and_unfinished_work_is_preserved(self):
        questions=[]
        for reason,mode in [('概念不清','concept'),('代码看不懂','trace'),('粗心','check')]:
            session=self.start(reason)
            self.assertEqual(session['question']['training']['mode'],mode)
            self.assertEqual(len(session['question']['hints']),2)
            self.assertNotIn('answer',session['question'])
            self.assertNotIn('analysis',session['question'])
            questions.append(session['question']['question'])
            again=self.client.post('/api/practice/start',headers=self.headers,json={
                'attempt_id':session['source_attempt_id'],'question_index':0,'reason':'不确定'}).json()
            self.assertEqual(again['id'],session['id'])
            self.assertEqual(again['reason'],reason)
            self.assertEqual(self.submit(session).json()['score'],1)
        self.assertEqual(len(set(questions)),3)

    def test_due_queue_daily_task_and_idempotent_review_submission(self):
        session=self.make_due()
        hub=self.hub();entry=hub['review_queue'][0]
        self.assertTrue(entry['is_due'])
        task=next(task for task in hub['today']['tasks'] if task['kind']=='review')
        task_id=task['id']
        self.assertFalse(task['done'])
        response=self.review(session)
        self.assertEqual(response.status_code,200,response.text)
        review=response.json()
        self.assertEqual(review['purpose'],'review')
        self.assertEqual(review['review_due_at'],entry['due_at'])
        self.assertEqual(self.review(session).json()['id'],review['id'])
        deferred=self.client.post(f"/api/practice/{review['id']}/defer",headers=self.headers,json={})
        self.assertEqual(deferred.status_code,409,deferred.text)
        self.assertEqual(self.hub()['review_queue'][0]['due_at'],entry['due_at'])
        other=self.login('student2','222222')
        self.assertEqual(self.review(session,other).status_code,404)
        self.assertEqual(self.client.get('/api/learning/hub',headers=other).json()['review_queue'],[])
        key=str(uuid.uuid4())
        first=self.submit(review,submission_id=key)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(self.submit(review,submission_id=key).json(),first.json())
        after=self.hub()
        self.assertEqual(after['review_queue'][0]['streak'],1)
        self.assertFalse(after['review_queue'][0]['is_due'])
        self.assertTrue(next(task for task in after['today']['tasks'] if task['id']==task_id)['done'])
        self.assertEqual(self.review(session).status_code,409)
        profile=self.client.get('/api/student/1',headers=self.headers).json()
        self.assertEqual(profile['review_queue'],after['review_queue'])

    def test_hint_usage_is_owned_monotonic_frozen_on_submit_and_does_not_advance_streak(self):
        session=self.make_due();self.hub()
        review=self.review(session).json()
        path=f"/api/practice/{review['id']}/hint"
        other=self.login('student2','222222')
        self.assertEqual(self.client.post(path,headers=other,json={'level':1}).status_code,404)
        self.assertEqual(self.client.post(path,headers=self.headers,json={'level':3}).status_code,422)
        self.assertEqual(self.client.post(path,headers=self.headers,json={'level':2}).json()['hint_level'],2)
        self.assertEqual(self.client.post(path,headers=self.headers,json={'level':1}).json()['hint_level'],2)
        graded=self.submit(review).json()
        self.assertEqual(graded['hint_level'],2)
        self.assertEqual(graded['score'],1)
        self.assertEqual(self.hub()['review_queue'][0]['streak'],0)
        self.assertEqual(self.client.post(path,headers=self.headers,json={'level':2}).status_code,409)
        profile=self.client.get('/api/student/1',headers=self.headers).json()['profile_evolution']
        self.assertEqual(profile['topics'][0]['state'],'提示后答对')

    def test_feedback_suspends_and_withdrawal_restores_review_evidence(self):
        session=self.make_due()
        before=self.hub()['review_queue'][0]
        body={'plan_id':session['plan_id'],'question_index':0,'category':'答案有疑问'}
        self.client.post('/api/questions/feedback',headers=self.headers,json=body)
        blocked=self.hub()
        self.assertTrue(blocked['review_queue'][0]['suspended'])
        self.assertFalse(any(task['kind']=='review' for task in blocked['today']['tasks']))
        self.assertEqual(self.review(session).status_code,409)
        self.client.post('/api/questions/feedback',headers=self.headers,json={**body,'status':'withdrawn'})
        restored=self.hub()['review_queue'][0]
        self.assertEqual(restored['due_at'],before['due_at'])
        self.assertTrue(restored['is_due'])

    def test_source_feedback_after_review_started_blocks_hint_and_submit_until_withdrawn(self):
        session=self.make_due();self.hub()
        review=self.review(session).json()
        body={'plan_id':session['plan_id'],'question_index':0,'category':'答案有疑问'}
        response=self.client.post('/api/questions/feedback',headers=self.headers,json=body)
        self.assertEqual(response.status_code,200,response.text)
        self.assert_review_rejected_without_new_evidence(review)
        blocked=self.hub()
        self.assertTrue(blocked['review_queue'][0]['suspended'])
        self.assertFalse(any(task['kind']=='review' for task in blocked['today']['tasks']))
        response=self.client.post('/api/questions/feedback',headers=self.headers,json={**body,'status':'withdrawn'})
        self.assertEqual(response.status_code,200,response.text)
        self.assertEqual(self.review(session).json()['id'],review['id'])
        self.assertEqual(self.submit(review).status_code,200)
        self.assertEqual(self.hub()['review_queue'][0]['streak'],1)

    def test_later_ordinary_failure_invalidates_old_review_slot_and_unfinished_daily_task(self):
        session=self.make_due()
        initial=self.hub()
        due=initial['review_queue'][0]['due_at']
        task_id=next(task['id'] for task in initial['today']['tasks'] if task['kind']=='review')
        review=self.review(session).json()
        ordinary=self.another_practice(session)
        self.assertEqual(ordinary['purpose'],'practice')
        result=self.submit(ordinary,correct=False)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['score'],0)
        after=self.hub()
        self.assertNotEqual(after['review_queue'][0]['due_at'],due)
        self.assertFalse(after['review_queue'][0]['is_due'])
        self.assertIsNone(after['review_queue'][0]['pending_practice_id'])
        self.assertFalse(any(task['id']==task_id for task in after['today']['tasks']))
        self.assert_review_rejected_without_new_evidence(review)

    def test_review_completion_keeps_ordinary_practice_and_daily_task_separate(self):
        session=self.start()
        self.assertEqual(self.submit(session).status_code,200)
        ordinary=self.another_practice(session)
        before=self.hub()
        practice_task=next(task for task in before['today']['tasks'] if task['kind']=='practice')
        self.assertFalse(practice_task['done'])
        with closing(get_connection()) as conn, conn:
            conn.execute('UPDATE practice_sessions SET completed_at=? WHERE id=?',
                ((datetime.now(timezone.utc)-timedelta(days=3)).strftime('%Y-%m-%d %H:%M:%S'),session['id']))
        due=self.hub()
        review_task=next(task for task in due['today']['tasks'] if task['kind']=='review')
        review=self.review(session).json()
        graded=self.submit(review)
        self.assertEqual(graded.status_code,200,graded.text)
        after=self.hub()
        self.assertTrue(next(task for task in after['today']['tasks'] if task['id']==review_task['id'])['done'])
        self.assertFalse(next(task for task in after['today']['tasks'] if task['kind']=='practice')['done'])
        wrong=next(item for item in after['wrong'] if item['plan_id']==session['plan_id'])
        self.assertEqual(wrong['practice']['id'],ordinary['id'])
        self.assertIsNone(wrong['practice']['result'])
        self.assertEqual(self.submit(ordinary).status_code,200)
        self.assertTrue(next(task for task in self.hub()['today']['tasks'] if task['kind']=='practice')['done'])

    def test_additive_practice_migration_preserves_original_data(self):
        session=self.start()
        with closing(get_connection()) as conn, conn:
            before=conn.execute('SELECT question_json FROM practice_sessions WHERE id=?',(session['id'],)).fetchone()[0]
            for column in ('purpose','review_due_at','hint_level'):
                conn.execute('ALTER TABLE practice_sessions DROP COLUMN '+column)
        init_database();init_database()
        with closing(get_connection()) as conn:
            row=conn.execute('SELECT * FROM practice_sessions WHERE id=?',(session['id'],)).fetchone()
            self.assertEqual(row['question_json'],before)
            self.assertEqual(row['purpose'],'practice')
            self.assertEqual(row['hint_level'],0)
