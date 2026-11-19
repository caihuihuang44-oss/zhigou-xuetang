import unittest
import json
import uuid
from concurrent.futures import ThreadPoolExecutor

from backend import database as db
from backend.quiz_service import grade_question, submit_quiz_atomic
from backend import test_plans


class AtomicQuizTests(unittest.TestCase):
    setUp = test_plans.PlanPersistenceTests.setUp
    login = test_plans.PlanPersistenceTests.login
    generate = test_plans.PlanPersistenceTests.generate

    def payload(self, plan_id):
        return {'plan_id':plan_id, 'submission_id':str(uuid.uuid4()),
                'answers':[{'question_index':0,'answer':'A'}]}

    def test_option_labels_text_booleans_and_manual_questions(self):
        for expected in ['A', 'A. 队列', '队列']:
            question = {'options':['A. 队列','B. 栈'], 'answer':expected}
            for answer in ['A', '队列', 'A. 队列']:
                self.assertTrue(grade_question(question, answer, 0)['is_correct'])
            self.assertFalse(grade_question(question, '', 0)['is_correct'])
        self.assertTrue(grade_question({'type':'判断题','answer':'正确'}, 'true', 0)['is_correct'])
        self.assertFalse(grade_question({'type':'填空题','answer':'Node'}, 'node', 0)['is_correct'])
        self.assertIsNone(grade_question({'type':'programming','answer':'code'}, 'code', 0)['is_correct'])
        self.assertIsNone(grade_question({'options':['x','x'],'answer':'x'}, 'x', 0)['is_correct'])

    def test_boolean_options_and_duplicate_contents(self):
        for expected in [True, 'true', '正确', 'A']:
            question = {'type':'判断题', 'options':['A. 正确','B. 错误'], 'answer':expected}
            for answer in ['true', '正确', 'A', 'A. 正确']:
                result = grade_question(question, answer, 0)
                self.assertTrue(result['is_correct'], (expected, answer))
                self.assertEqual(result['correct_option_index'], 0)
            self.assertFalse(grade_question(question, 'false', 0)['is_correct'])
            self.assertFalse(grade_question(question, '', 0)['is_correct'])
        question = {'type':'boolean','options':['true','false'],'answer':False}
        self.assertTrue(grade_question(question, '错误', 0)['is_correct'])
        self.assertIsNone(grade_question({'options':['A. x','B. x'],'answer':'A'}, 'A', 0)['is_correct'])

    def test_failure_at_final_result_write_rolls_back_profile_and_all_records(self):
        plan = self.generate()
        conn = db.get_connection()
        try:
            before = conn.execute('SELECT profile_json FROM student_profile WHERE student_id=1').fetchone()[0]
            conn.execute("CREATE TRIGGER reject_result BEFORE UPDATE OF result_json ON quiz_attempts BEGIN SELECT RAISE(ABORT,'final failure'); END")
            conn.commit()
            with self.assertRaises(Exception):
                submit_quiz_atomic('1',plan['plan_id'],str(uuid.uuid4()),[])
            for table in ['quiz_attempts','quiz_answers','learning_tasks']:
                self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0],0)
            self.assertEqual(conn.execute('SELECT profile_json FROM student_profile WHERE student_id=1').fetchone()[0], before)
        finally:
            conn.close()

    def test_all_manual_attempt_is_saved_without_a_numeric_score_or_wrong_answers(self):
        plan = self.generate()
        conn = db.get_connection()
        try:
            snapshot = json.loads(conn.execute('SELECT result_json FROM learning_plans WHERE id=?',(plan['plan_id'],)).fetchone()[0])
            snapshot['resources']['quiz'] = {'questions':[{'type':'programming','question':'code','answer':'return 0;'}]}
            conn.execute('UPDATE learning_plans SET result_json=? WHERE id=?',(json.dumps(snapshot),plan['plan_id']))
            conn.commit()
            result = submit_quiz_atomic('1',plan['plan_id'],str(uuid.uuid4()),[])
            self.assertEqual(result['total_score'],0)
            self.assertIsNone(result['score_percent'])
            self.assertEqual(result['wrong_points'],[])
            self.assertEqual(result['profile']['latest_assessment']['pending_review'],1)
            self.assertIsNone(conn.execute('SELECT is_correct FROM quiz_answers').fetchone()[0])
        finally:
            conn.close()

    def test_atomic_submission_and_idempotent_retry(self):
        plan = self.generate()
        payload = self.payload(plan['plan_id'])
        first = self.client.post('/api/quiz/submit',headers=self.headers,json=payload)
        retry = self.client.post('/api/quiz/submit',headers=self.headers,json=payload)
        self.assertEqual(first.status_code, 200, first.text)
        self.assertEqual(first.json(), retry.json())
        self.assertEqual(first.json()['score'], 1)
        conn = db.get_connection()
        try:
            for table in ['quiz_attempts','quiz_answers','learning_tasks']:
                self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 1)
        finally:
            conn.close()

    def test_changed_retry_and_foreign_plan_are_rejected(self):
        payload = self.payload(self.generate()['plan_id'])
        self.client.post('/api/quiz/submit',headers=self.headers,json=payload)
        payload['answers'][0]['answer'] = 'B'
        self.assertEqual(self.client.post('/api/quiz/submit',headers=self.headers,json=payload).status_code,409)
        other = self.login('student2','222222')
        self.assertEqual(self.client.post('/api/quiz/submit',headers=other,json=payload).status_code,404)

    def test_failure_after_attempt_insert_rolls_back_everything(self):
        plan = self.generate()
        conn = db.get_connection()
        try:
            conn.execute("CREATE TRIGGER reject_answer BEFORE INSERT ON quiz_answers BEGIN SELECT RAISE(ABORT,'failure'); END")
            conn.commit()
            with self.assertRaises(Exception):
                submit_quiz_atomic('1',plan['plan_id'],str(uuid.uuid4()),[])
            for table in ['quiz_attempts','quiz_answers','learning_tasks']:
                self.assertEqual(conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0],0)
        finally:
            conn.close()

    def test_concurrent_retries_commit_once(self):
        plan = self.generate()
        key = str(uuid.uuid4())
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda _:submit_quiz_atomic('1',plan['plan_id'],key,[]), range(2)))
        self.assertEqual(results[0]['attempt_id'],results[1]['attempt_id'])

    def test_duplicate_or_unknown_question_index_is_rejected(self):
        payload = self.payload(self.generate()['plan_id'])
        payload['answers'] *= 2
        self.assertEqual(self.client.post('/api/quiz/submit',headers=self.headers,json=payload).status_code,422)
        payload['answers'] = [{'question_index':99,'answer':'x'}]
        self.assertEqual(self.client.post('/api/quiz/submit',headers=self.headers,json=payload).status_code,422)
