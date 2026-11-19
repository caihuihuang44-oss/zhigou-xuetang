import os
from contextlib import closing
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from backend import database as db
from backend.plan_service import save_learning_plan
from backend.quiz_service import submit_quiz_atomic
from backend.request_models import QuizRequest


class QuizMigrationTests(unittest.TestCase):
    def test_legacy_answers_preserved_and_submission_retries_save_once(self):
        with tempfile.TemporaryDirectory() as directory, patch.object(db, 'DB_PATH', Path(directory)/'legacy.db'), patch.dict(os.environ, {'EDUAGENT_DEMO_MODE': '0'}):
            db.init_database()
            with closing(db.get_connection()) as conn, conn:
                conn.execute("INSERT INTO users(id,username,password,password_scheme) VALUES (1,'test','','test')")
                conn.execute("INSERT INTO quiz_attempts(id,student_id,score,total_score) VALUES (1,1,1,1)")
                conn.execute('DROP TABLE quiz_answers')
                conn.execute('''CREATE TABLE quiz_answers(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, attempt_id INTEGER NOT NULL,
                    question TEXT NOT NULL, student_answer TEXT, correct_answer TEXT,
                    is_correct INTEGER DEFAULT 0, create_time TIMESTAMP DEFAULT CURRENT_TIMESTAMP)''')
                conn.execute("INSERT INTO quiz_answers(attempt_id,question,student_answer,correct_answer,is_correct) VALUES (1,'old','A','A',1)")
            db.init_database()
            db.init_database()
            with closing(db.get_connection()) as conn, conn:
                row = conn.execute('SELECT * FROM quiz_answers').fetchone()
                self.assertEqual(row['student_id'], 1)
                self.assertEqual(row['question'], 'old')
            plan_id = save_learning_plan('1', 'test', {'profile': {}, 'resources': {'quiz': {'questions': [
                {'question': 'choose', 'options': ['yes','no'], 'answer': 'A'},
                {'question': 'code', 'type': '编程题', 'answer': 'example'}]}}})
            req = QuizRequest(plan_id=plan_id, submission_id=str(uuid.uuid4()), answers=[
                {'question_index': 0, 'answer': 'A'}, {'question_index': 1, 'answer': 'my code'}])
            first = submit_quiz_atomic('1', req.plan_id, str(req.submission_id), req.answers)
            second = submit_quiz_atomic('1', req.plan_id, str(req.submission_id), req.answers)
            self.assertEqual(first, second)
            self.assertEqual(first['score'], 1)
            with closing(db.get_connection()) as conn, conn:
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM quiz_answers').fetchone()[0], 3)
                self.assertEqual(conn.execute('SELECT COUNT(*) FROM quiz_attempts').fetchone()[0], 2)
                self.assertIsNone(conn.execute("SELECT is_correct FROM quiz_answers WHERE question='code'").fetchone()[0])
