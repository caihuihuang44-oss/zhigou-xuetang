import copy
import json
from contextlib import closing
import unittest
import uuid
from backend import test_plans as fixtures
from backend.plan_service import save_learning_plan
from backend.practice_service import variant_question
from backend.quiz_service import grade_question
from backend.database import get_connection


def practice_answer(session_id, correct=True):
    with closing(get_connection()) as conn:
        question=json.loads(conn.execute('SELECT question_json FROM practice_sessions WHERE id=?',(session_id,)).fetchone()[0])
    return question['answer'] if correct else next(option for option in question['options'] if option!=question['answer'])


class PracticeTests(unittest.TestCase):
    setUp = fixtures.PlanPersistenceTests.setUp
    login = fixtures.PlanPersistenceTests.login

    def wrong_attempt(self):
        data = copy.deepcopy(fixtures.SNAPSHOT)
        data['resources']['quiz']['questions'][0]['knowledge_point'] = '链表插入删除'
        plan_id = save_learning_plan('1','专项测试',data)
        result = self.client.post('/api/quiz/submit',headers=self.headers,json={
            'plan_id':plan_id,'submission_id':str(uuid.uuid4()),'answers':[{'question_index':0,'answer':'B'}]})
        self.assertEqual(result.status_code,200,result.text)
        return plan_id,result.json()['attempt_id']

    def test_variants_are_deterministically_graded(self):
        for point in ['链表插入删除','二叉树遍历','排序算法']:
            for seed in range(30):
                question,kind = variant_question({'knowledge_point':point},seed)
                self.assertEqual(kind,'规则校验变式')
                self.assertEqual(len(set(question['options'])),4)
                self.assertTrue(grade_question(question,question['answer'],0)['is_correct'])

    def test_start_grade_retry_and_restore_are_isolated(self):
        plan,attempt = self.wrong_attempt()
        body={'attempt_id':attempt,'question_index':0,'reason':'概念不清'}
        started=self.client.post('/api/practice/start',headers=self.headers,json=body)
        self.assertEqual(started.status_code,200,started.text)
        session=started.json()
        self.assertNotIn('answer',session['question'])
        self.assertNotIn('analysis',session['question'])
        self.assertEqual(self.client.post('/api/practice/start',headers=self.headers,json=body).json()['id'],session['id'])
        other=self.login('student2','222222')
        self.assertEqual(self.client.post('/api/practice/start',headers=other,json=body).status_code,404)
        correct=practice_answer(session['id'])
        submit={'plan_id':plan,'practice_id':session['id'],'submission_id':str(uuid.uuid4()),'answers':[{'question_index':0,'answer':correct}]}
        result=self.client.post('/api/quiz/submit',headers=self.headers,json=submit)
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()['score'],1)
        self.assertEqual(self.client.post('/api/quiz/submit',headers=self.headers,json=submit).json(),result.json())
        submit['submission_id']=str(uuid.uuid4())
        self.assertEqual(self.client.post('/api/quiz/submit',headers=self.headers,json=submit).status_code,409)
        hub=self.client.get('/api/learning/hub',headers=self.headers).json()
        self.assertEqual(hub['sessions'][0]['result']['score'],1)
        self.assertEqual(self.client.get('/api/learning/hub',headers=other).json()['sessions'],[])

    def test_defer_and_validation(self):
        plan,attempt=self.wrong_attempt()
        body={'attempt_id':attempt,'question_index':0,'reason':'不确定'}
        session=self.client.post('/api/practice/start',headers=self.headers,json=body).json()
        response=self.client.post(f"/api/practice/{session['id']}/defer",headers=self.headers,json={})
        self.assertEqual(response.status_code,200)
        self.assertTrue(response.json()['due_at'])
        self.assertEqual(self.client.post('/api/practice/start',headers=self.headers,json={**body,'reason':'inferred'}).status_code,422)
        self.assertEqual(self.client.post('/api/practice/start',headers=self.headers,json={**body,'question_index':9}).status_code,422)

    def test_daily_tasks_and_prediction_are_persisted_without_trusting_client_grades(self):
        from backend.prediction_service import prediction_spec
        plan,attempt=self.wrong_attempt()
        today=self.client.get('/api/learning/hub',headers=self.headers).json()['today']
        self.assertEqual([t['kind'] for t in today['tasks']],['explain','animation','practice','programming'])
        self.assertEqual(self.client.get('/api/learning/hub',headers=self.headers).json()['today'],today)
        marked=self.client.post('/api/learning/today/explanation',headers=self.headers,json={})
        self.assertTrue(marked.json()['tasks'][0]['done'])
        topic=today['tasks'][1]['topic']
        trace=self.client.post('/api/resources/animation/trace',headers=self.headers,json={'student_id':'1','plan_id':plan,'topic':topic}).json()
        checkpoint=trace['checkpoints'][0]
        self.assertNotIn('correct_answer',checkpoint)
        body={'topic':topic,'checkpoint':checkpoint['id'],'answer':prediction_spec(topic)['correct_answer'],'submission_id':str(uuid.uuid4())}
        predicted=self.client.post('/api/animation/predict',headers=self.headers,json=body)
        self.assertEqual(predicted.status_code,200,predicted.text)
        self.assertTrue(predicted.json()['is_correct'])
        self.assertEqual(self.client.post('/api/animation/predict',headers=self.headers,json=body).json(),predicted.json())
        self.assertEqual(self.client.post('/api/animation/predict',headers=self.headers,json={**body,'is_correct':True}).status_code,422)
        body['answer']=next(option for option in checkpoint['options'] if option != body['answer'])
        self.assertEqual(self.client.post('/api/animation/predict',headers=self.headers,json=body).status_code,409)
        today=self.client.get('/api/learning/hub',headers=self.headers).json()['today']
        self.assertTrue(today['tasks'][1]['done'])
        other=self.login('student2','222222')
        other_trace=self.client.post('/api/resources/animation/trace',headers=other,json={'student_id':'2','topic':'list-insert'}).json()
        self.assertIsNone(other_trace['previous_prediction'])

    def test_checkpoint_matches_real_trace(self):
        from backend.prediction_service import prediction_spec
        from backend.animation_trace import animation_trace, TOPICS
        for topic in TOPICS:
            checkpoint=prediction_spec(topic)
            trace=animation_trace(topic)
            self.assertLess(checkpoint['before_step'],len(trace['steps'])-1)
            if topic.startswith('tree-'):
                self.assertEqual(trace['steps'][checkpoint['before_step']+1]['output'][-1],checkpoint['correct_answer'])
            if topic=='bubble-sort':
                self.assertEqual([n['label'] for n in trace['steps'][checkpoint['before_step']]['nodes']][:2],['5','1'])
