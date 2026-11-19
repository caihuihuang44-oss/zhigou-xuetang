import copy
import json
import os
import threading
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

from backend import test_plans as fixtures
from backend.database import get_connection, init_database
from backend.plan_service import save_learning_plan
from backend.programming_questions import builtin_questions, normalize_programming_question, is_programming_question
from backend.quiz_service import grade_question


class ProgrammingTests(unittest.TestCase):
    login=fixtures.PlanPersistenceTests.login

    def setUp(self):
        for setting in (patch('dotenv.load_dotenv',return_value=False),patch.dict(os.environ,{
                'LLM_API_KEY':'isolated-test-key','LLM_BASE_URL':'http://127.0.0.1:1/v1'})):
            setting.start();self.addCleanup(setting.stop)
        fixtures.PlanPersistenceTests.setUp(self)

    def body(self,question_id='builtin:list-insert',code='  int f(void) {\n\treturn 0;\n}\n'):
        return {'question_id':question_id,'code':code,'submission_id':str(uuid.uuid4())}

    def submit(self,body=None,headers=None):
        return self.client.post('/api/programming/submit',headers=headers or self.headers,json=body or self.body())

    def review(self,identifier,headers=None):
        return self.client.post(f'/api/programming/attempts/{identifier}/review',headers=headers or self.headers,json={})

    def plan(self):
        snapshot=copy.deepcopy(fixtures.SNAPSHOT)
        snapshot['resources']['quiz']['questions'].append({'type':'编程题','question':'实现空树判断','answer':'int empty(void *p) { return p == 0; }','analysis':'检查空指针','knowledge_point':'二叉树'})
        return save_learning_plan('1','编程方案',snapshot)

    def test_catalog_and_legacy_question_normalization_never_invent_templates(self):
        questions=builtin_questions()
        self.assertEqual(len({q['id'] for q in questions}),4)
        questions[0]['examples'][0]['input']='changed'
        self.assertNotEqual(builtin_questions()[0]['examples'][0]['input'],'changed')
        legacy={'type':'代码题','question':'写一个函数','answer':'```c\nreturn 0;\n```'}
        normalized=normalize_programming_question(legacy,'plan:1:0')
        self.assertEqual(normalized['starter_code'],'')
        self.assertEqual(normalized['examples'],[])
        self.assertEqual(normalized['answer'],'return 0;')
        self.assertTrue(is_programming_question(legacy))
        self.assertFalse(is_programming_question({'type':'选择题','question':'读代码'}))
        for kind in ['编程题','代码题','coding','code','programming','程序设计题']:
            self.assertIsNone(grade_question({'type':kind,'answer':'A','options':['A','B']},'A',0)['is_correct'])

    def test_owned_catalog_combines_plan_questions_and_hides_solutions(self):
        plan=self.plan()
        response=self.client.get(f'/api/programming/questions?plan_id={plan}',headers=self.headers)
        self.assertEqual(response.status_code,200)
        questions=response.json()['questions']
        self.assertEqual(len(questions),13)
        self.assertEqual(questions[0]['id'],f'plan:{plan}:1')
        for question in questions:
            self.assertNotIn('answer',question);self.assertNotIn('analysis',question)
        other=self.login('student2','222222')
        self.assertEqual(self.client.get(f'/api/programming/questions?plan_id={plan}',headers=other).status_code,404)
        self.assertEqual(self.submit(self.body(f'plan:{plan}:1'),other).status_code,404)
        self.assertEqual(self.submit(self.body(f'plan:{plan}:0')).status_code,404)
        self.assertEqual(self.client.get('/api/programming/attempts').status_code,401)

    def test_save_preserves_code_retry_once_and_does_not_affect_quiz_or_profile(self):
        body=self.body()
        first=self.submit(body)
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json()['code'],body['code'])
        self.assertTrue(first.json()['reference_answer'])
        self.assertEqual(self.submit(body).json(),first.json())
        self.assertEqual(self.submit({**body,'code':'changed'}).status_code,409)
        with closing(get_connection()) as conn:
            for table in ['quiz_attempts','quiz_answers','student_profile','learning_tasks']:
                self.assertEqual(conn.execute('SELECT count(*) FROM '+table).fetchone()[0],0,table)
            self.assertEqual(conn.execute('SELECT count(*) FROM programming_attempts').fetchone()[0],1)
        history=self.client.get('/api/programming/attempts',headers=self.headers).json()['attempts']
        self.assertEqual(history,[first.json()])
        other=self.login('student2','222222')
        self.assertEqual(self.client.get('/api/programming/attempts',headers=other).json()['attempts'],[])
        self.assertEqual(self.review(first.json()['id'],other).status_code,404)

    def test_empty_oversized_and_client_grades_are_rejected(self):
        for code in ['', ' \n\t ', 'x'*10001]:
            self.assertEqual(self.submit(self.body(code=code)).status_code,422)
        self.assertEqual(self.submit({**self.body(),'score':100}).status_code,422)
        self.assertEqual(self.submit(self.body('builtin:unknown')).status_code,404)
        self.assertEqual(self.submit(self.body('plan:999999999999999999999999:0')).status_code,404)
        self.assertEqual(self.client.get('/api/programming/questions?plan_id=999999999999999999999999',headers=self.headers).status_code,404)
        self.assertEqual(self.review(999999999999999999999999).status_code,404)

    def test_concurrent_save_retries_create_one_record(self):
        from backend.programming_service import submit_programming
        body=self.body()
        with ThreadPoolExecutor(max_workers=2) as pool:
            saved=list(pool.map(lambda _:submit_programming('1',body['question_id'],body['code'],body['submission_id']),range(2)))
        self.assertEqual(saved[0]['id'],saved[1]['id'])

    def test_review_failure_preserves_code_and_retry_caches_review_without_db_lock(self):
        saved=self.submit().json()
        with patch('backend.programming_service.call_review_model',side_effect=RuntimeError('private provider detail')):
            response=self.review(saved['id'])
        self.assertEqual(response.status_code,503)
        self.assertNotIn('private provider',response.text)
        self.assertIsNone(self.client.get('/api/programming/attempts',headers=self.headers).json()['attempts'][0]['review'])
        def generate(prompt):
            self.assertIn(saved['code'],json.loads(prompt.split('以下是待分析材料：\n')[1])['学生代码'])
            with closing(get_connection()) as conn:
                conn.execute('BEGIN IMMEDIATE');conn.rollback()
            return '静态分析建议，未编译运行。检查空指针。'
        with patch('backend.programming_service.call_review_model',side_effect=generate) as model:
            first=self.review(saved['id']);second=self.review(saved['id'])
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json(),second.json())
        self.assertEqual(first.json()['code'],saved['code'])
        self.assertEqual(model.call_count,1)

    def test_pending_feedback_blocks_new_code_and_review_without_losing_saved_code(self):
        plan=self.plan();body=self.body(f'plan:{plan}:1');saved=self.submit(body).json()
        feedback={'plan_id':plan,'question_index':1,'category':'答案有疑问'}
        self.client.post('/api/questions/feedback',headers=self.headers,json=feedback)
        self.assertEqual(self.submit(self.body(f'plan:{plan}:1')).status_code,409)
        self.assertEqual(self.review(saved['id']).status_code,409)
        self.assertEqual(self.submit(body).json()['id'],saved['id'])
        self.assertTrue(self.client.get(f'/api/programming/questions?plan_id={plan}',headers=self.headers).json()['questions'][0]['feedback_pending'])
        with patch('backend.programming_service.call_review_model',return_value='静态分析建议'):
            self.client.post('/api/questions/feedback',headers=self.headers,json={**feedback,'status':'withdrawn'})
            self.assertEqual(self.review(saved['id']).status_code,200)

    def test_feedback_arriving_during_review_prevents_review_writeback(self):
        plan=self.plan();saved=self.submit(self.body(f'plan:{plan}:1')).json()
        def generate(_):
            self.client.post('/api/questions/feedback',headers=self.headers,json={'plan_id':plan,'question_index':1,'category':'答案有疑问'})
            return '静态分析建议'
        with patch('backend.programming_service.call_review_model',side_effect=generate):
            self.assertEqual(self.review(saved['id']).status_code,409)
        self.assertIsNone(self.client.get('/api/programming/attempts',headers=self.headers).json()['attempts'][0]['review'])

    def test_concurrent_review_rejects_duplicate_model_work(self):
        saved=self.submit().json();entered=threading.Event();release=threading.Event()
        def generate(_):
            entered.set();release.wait(5);return '静态分析建议'
        with patch('backend.programming_service.call_review_model',side_effect=generate) as model, ThreadPoolExecutor(max_workers=2) as pool:
            future=pool.submit(self.review,saved['id'])
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.review(saved['id']).status_code,409)
            finally:release.set()
            self.assertEqual(future.result().status_code,200)
            self.assertEqual(model.call_count,1)

    def test_snapshot_and_additive_migration_preserve_records(self):
        plan=self.plan();saved=self.submit(self.body(f'plan:{plan}:1')).json()
        with closing(get_connection()) as conn,conn:
            data=json.loads(conn.execute('SELECT result_json FROM learning_plans WHERE id=?',(plan,)).fetchone()[0])
            data['resources']['quiz']['questions'][1]['answer']='Changed reference'
            conn.execute('UPDATE learning_plans SET result_json=? WHERE id=?',(json.dumps(data),plan))
        init_database();init_database()
        restored=self.client.get('/api/programming/attempts',headers=self.headers).json()['attempts'][0]
        self.assertEqual(restored,saved)
