import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from backend import database as db
from backend.passwords import verify_password


class AuthValidationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        config = patch.dict(os.environ, {'EDUAGENT_DEMO_MODE':'0'})
        config.start(); self.addCleanup(config.stop)
        database = patch.object(db, 'DB_PATH', Path(temp.name)/'auth.db')
        database.start(); self.addCleanup(database.stop)
        db.init_database()
        from backend.main import app
        self.client = TestClient(app)

    def register(self, password=' safe-password '):
        return self.client.post('/api/register',json={'username':'learner','password':password,'nickname':'学习者'})

    def login(self, password=' safe-password '):
        return self.client.post('/api/login',json={'username':'learner','password':password})

    def test_new_password_is_hashed_and_whitespace_is_preserved(self):
        self.assertEqual(self.register().status_code,200)
        row = db.get_user_by_username('learner')
        self.assertNotEqual(row['password'],' safe-password ')
        self.assertTrue(verify_password(' safe-password ',row['password']))
        self.assertEqual(self.login().status_code,200)
        self.assertEqual(self.login('safe-password').status_code,401)
        self.assertEqual(self.register().status_code,409)

    def test_legacy_plaintext_is_migrated_once_and_login_still_works(self):
        conn = db.get_connection()
        try:
            conn.execute('ALTER TABLE users DROP COLUMN password_scheme')
            conn.execute("INSERT INTO users(username,password,nickname) VALUES ('learner','123456','legacy')")
            conn.commit()
        finally:
            conn.close()
        db.init_database()
        hashed = db.get_user_by_username('learner')['password']
        self.assertNotEqual(hashed,'123456')
        self.assertEqual(self.login('123456').status_code,200)
        db.init_database()
        self.assertEqual(db.get_user_by_username('learner')['password'],hashed)

    def test_logout_revokes_only_the_supplied_session(self):
        self.register()
        first = self.login().json()['access_token']
        second = self.login().json()['access_token']
        self.client.post('/api/logout',headers={'Authorization':'Bearer '+first})
        self.assertEqual(self.client.get('/api/student/1',headers={'Authorization':'Bearer '+first}).status_code,401)
        self.assertEqual(self.client.get('/api/student/1',headers={'Authorization':'Bearer '+second}).status_code,200)

    def test_validation_does_not_echo_secrets(self):
        for username, password in [('', 'secret'), ('has space', '12345678'), ('user', '      '), ('user', 's'*129)]:
            result = self.client.post('/api/register',json={'username':username,'password':password})
            self.assertEqual(result.status_code,422)
            self.assertNotIn('"input"',result.text)
        from backend.request_models import FullGenerateRequest, TutorChatRequest, ProgressRequest, RagQueryRequest
        for model, payload in [
            (FullGenerateRequest,{'student_id':'1','message':'  '}),
            (TutorChatRequest,{'question':'x'*4001}),
            (ProgressRequest,{'student_id':'1','resource_name':'quiz','progress':101}),
            (ProgressRequest,{'student_id':'1','resource_name':'quiz','completed':2}),
            (RagQueryRequest,{'query':'x','top_k':100}),
        ]:
            with self.assertRaises(ValueError): model(**payload)

    def test_login_attempts_are_limited_and_default_seed_is_disabled(self):
        self.assertIsNone(db.get_user_by_username('student1'))
        for _ in range(10):
            self.assertEqual(self.login('incorrect').status_code,401)
        self.assertEqual(self.login('incorrect').status_code,429)

    def test_database_password_change_hashes_and_revokes_sessions(self):
        self.register()
        token = self.login().json()['access_token']
        db.update_password('learner','new-password')
        self.assertEqual(self.login('new-password').status_code,200)
        self.assertEqual(self.login().status_code,401)
        self.assertEqual(self.client.get('/api/student/1',headers={'Authorization':'Bearer '+token}).status_code,401)
