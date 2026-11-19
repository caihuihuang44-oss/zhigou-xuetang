import unittest
from backend import test_practice as fixtures
from backend.daily_learning import today_key


class DailyStatusTests(unittest.TestCase):
    setUp = fixtures.PracticeTests.setUp
    login = fixtures.PracticeTests.login
    wrong_attempt = fixtures.PracticeTests.wrong_attempt

    def test_header_and_learning_center_share_daily_tasks(self):
        self.wrong_attempt()
        hub = self.client.get('/api/learning/hub', headers=self.headers).json()
        history = self.client.get('/api/student/1', headers=self.headers).json()
        self.assertEqual(history['today'], hub['today'])
        self.client.post('/api/learning/today/explanation', headers=self.headers, json={})
        updated = self.client.get('/api/student/1', headers=self.headers).json()['today']
        self.assertTrue(updated['tasks'][0]['done'])

    def test_health_only_reports_backend_connection_and_date(self):
        response = self.client.get('/api/health')
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {'status':'ok', 'day':today_key()})
