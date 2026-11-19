import unittest
import tempfile
from unittest.mock import patch
from pathlib import Path

from fastapi.testclient import TestClient

from backend import database as db


class ApiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.database = patch.object(db, 'DB_PATH', Path(cls.temp.name) / 'api.db')
        cls.database.start()
        cls.addClassCleanup(cls.database.stop)
        from backend.main import app, get_current_user
        cls.app = app
        cls.client = TestClient(app)
        app.dependency_overrides[get_current_user] = lambda: {"id": 7, "username": "test-user"}

    @classmethod
    def tearDownClass(cls):
        cls.app.dependency_overrides.clear()

    def test_student_cannot_read_another_account(self):
        response = self.client.get("/api/student/8")
        self.assertEqual(response.status_code, 403)

    @patch("backend.main.get_conversation", return_value={"id": 11, "student_id": "8"})
    def test_student_cannot_read_another_conversation(self, get_conversation):
        response = self.client.get("/api/tutor/history/11")
        self.assertEqual(response.status_code, 403)

    def test_legacy_individual_answers_are_disabled(self):
        self.assertEqual(self.client.post('/api/quiz/answer', json={}).status_code, 410)

    def test_quiz_does_not_accept_client_scores(self):
        response = self.client.post('/api/quiz/submit', json={
            'student_id':'7', 'score':999, 'total_score':1
        })
        self.assertEqual(response.status_code, 422)

    @patch("backend.main.save_progress", return_value=9)
    def test_progress_is_persisted(self, save_progress):
        response = self.client.post("/api/progress", json={
            "student_id": "7", "resource_name": "quiz", "progress": 100, "completed": 1
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["progress_id"], 9)
        save_progress.assert_called_once_with("7", "quiz", 100, 1)

    def test_client_cannot_directly_write_assessment(self):
        response = self.client.post('/api/learning/reflect', json={
            'student_id':'7', 'score_percent':100, 'wrong_points':[]
        })
        self.assertEqual(response.status_code, 410)

    def test_full_generate_requires_student_id(self):
        response = self.client.post("/api/agent/full-generate", json={"message": "复习链表"})
        self.assertEqual(response.status_code, 422)

    @patch("backend.main.save_generated_resource", return_value=21)
    @patch("backend.main.generate_ppt")
    def test_ppt_resource_returns_download_url(self, generate_ppt, save_resource):
        generate_ppt.return_value = Path("backend/generated/ppt/test.pptx")
        response = self.client.post("/api/resources/ppt", json={
            "student_id": "7", "profile": {}, "plan": "# 学习路径\n- 复习链表"
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resource_id"], 21)
        self.assertIn("/api/resources/download/21", response.json()["download_url"])

    @patch("backend.main.save_generated_resource", return_value=22)
    @patch("backend.main.generate_animation")
    def test_animation_resource_returns_download_url(self, generate_animation, save_resource):
        generate_animation.return_value = Path("backend/generated/animations/test.gif")
        response = self.client.post("/api/resources/animation", json={
            "student_id": "7", "profile": {"weak_points": ["二叉树"]}
        })
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["resource_id"], 22)
        self.assertIn("/api/resources/download/22", response.json()["download_url"])


if __name__ == "__main__":
    unittest.main()
