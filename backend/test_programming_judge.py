import copy
import json
import os
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from unittest.mock import patch

from fastapi import HTTPException
from backend import test_plans as fixtures
from backend import test_programming_api as coding_fixtures
from backend.database import get_connection, init_database


RESULT={'status':'tested','compiler_output':'','passed':1,'total':1,'cases':[{'title':'空表','passed':True}],
        'runtime':'WebAssembly / C11','scope':'测试用例'}


class ProgrammingJudgeTests(unittest.TestCase):
    login=fixtures.PlanPersistenceTests.login
    body=coding_fixtures.ProgrammingTests.body
    submit=coding_fixtures.ProgrammingTests.submit
    plan=coding_fixtures.ProgrammingTests.plan

    def setUp(self):
        for setting in (patch('dotenv.load_dotenv',return_value=False),patch.dict(os.environ,{
                'LLM_API_KEY':'isolated-test-key','LLM_BASE_URL':'http://127.0.0.1:1/v1'})):
            setting.start();self.addCleanup(setting.stop)
        fixtures.PlanPersistenceTests.setUp(self)

    def run_code(self,identifier,headers=None):
        return self.client.post(f'/api/programming/attempts/{identifier}/run',headers=headers or self.headers,json={})

    def history(self,identifier,headers=None):
        return self.client.get(f'/api/programming/attempts/{identifier}/run',headers=headers or self.headers)

    def test_saved_code_runs_once_and_restores_the_same_version_without_changing_learning_evidence(self):
        saved=self.submit().json()
        with closing(get_connection()) as conn:
            before={table:[tuple(row) for row in conn.execute('SELECT * FROM '+table)]
                    for table in ['student_profile','quiz_attempts','quiz_answers','daily_learning','programming_attempts']}
        self.assertIsNone(self.history(saved['id']).json()['result'])
        def execute(code,suite):
            self.assertEqual(code,saved['code'])
            self.assertEqual(len(suite['cases']),10)
            with closing(get_connection()) as conn:
                conn.execute('BEGIN IMMEDIATE');conn.rollback()
            return copy.deepcopy(RESULT)
        with patch('backend.programming_judge.execute_suite',side_effect=execute) as runner:
            first=self.run_code(saved['id']);second=self.run_code(saved['id'])
        self.assertEqual(first.status_code,200,first.text)
        self.assertEqual(first.json(),second.json())
        self.assertEqual(runner.call_count,1)
        self.assertEqual(self.history(saved['id']).json()['result'],first.json())
        with closing(get_connection()) as conn:
            for table,rows in before.items():self.assertEqual([tuple(row) for row in conn.execute('SELECT * FROM '+table)],rows,table)
        init_database()
        self.assertEqual(self.history(saved['id']).json()['result'],first.json())

    def test_owner_and_identifier_checks_reject_before_execution(self):
        saved=self.submit().json();other=self.login('student2','222222')
        with patch('backend.programming_judge.execute_suite') as runner:
            for identifier,headers in [(saved['id'],other),(0,self.headers),(10**30,self.headers),(99999,self.headers)]:
                self.assertEqual(self.run_code(identifier,headers).status_code,404)
                self.assertEqual(self.history(identifier,headers).status_code,404)
            self.assertEqual(self.client.post(f"/api/programming/attempts/{saved['id']}/run").status_code,401)
            runner.assert_not_called()

    def test_plan_question_is_not_assigned_unverified_tests_but_stage_questions_are_supported(self):
        plan=self.plan();saved=self.submit(self.body(f'plan:{plan}:1')).json()
        with patch('backend.programming_judge.execute_suite') as runner:
            self.assertEqual(self.run_code(saved['id']).status_code,422)
            self.assertEqual(self.history(saved['id']).json(),{'supported':False,'result':None})
            runner.assert_not_called()
        stage=self.submit(self.body('training:list-insert:completion')).json()
        with patch('backend.programming_judge.execute_suite',return_value=copy.deepcopy(RESULT)):
            self.assertEqual(self.run_code(stage['id']).status_code,200)

    def test_unavailable_service_keeps_code_and_can_retry_without_cached_failure(self):
        saved=self.submit().json()
        with patch('backend.programming_judge.execute_suite',side_effect=HTTPException(503,'环境暂不可用')):
            self.assertEqual(self.run_code(saved['id']).status_code,503)
        self.assertIsNone(self.history(saved['id']).json()['result'])
        with patch('backend.programming_judge.execute_suite',return_value=copy.deepcopy(RESULT)):
            self.assertEqual(self.run_code(saved['id']).status_code,200)
        self.assertEqual(self.client.get(f"/api/programming/attempts/{saved['id']}",headers=self.headers).json()['code'],saved['code'])

    def test_active_run_rejects_duplicate_and_excess_parallel_execution(self):
        one=self.submit().json();two=self.submit().json();entered=threading.Event();release=threading.Event()
        def execute(*_):
            entered.set();release.wait(5);return copy.deepcopy(RESULT)
        with patch('backend.programming_judge.execute_suite',side_effect=execute) as runner,ThreadPoolExecutor(max_workers=2) as pool:
            running=pool.submit(self.run_code,one['id'])
            try:
                self.assertTrue(entered.wait(3))
                self.assertEqual(self.run_code(one['id']).status_code,409)
                self.assertEqual(self.run_code(two['id']).status_code,429)
            finally:release.set()
            self.assertEqual(running.result().status_code,200)
            self.assertEqual(runner.call_count,1)

    def test_client_code_and_score_cannot_replace_the_saved_version(self):
        saved=self.submit().json()
        with patch('backend.programming_judge.execute_suite',return_value=copy.deepcopy(RESULT)) as runner:
            result=self.client.post(f"/api/programming/attempts/{saved['id']}/run",headers=self.headers,
                json={'code':'forged','passed':999,'cases':[]})
        self.assertEqual(result.status_code,200)
        self.assertEqual(runner.call_args.args[0],saved['code'])
        self.assertEqual(result.json()['passed'],1)
