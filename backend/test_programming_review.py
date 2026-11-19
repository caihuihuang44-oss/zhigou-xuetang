"""Structured AI suggestions preserve evidence and never act as execution results."""
import copy
import json
import os
import unittest
import uuid
from contextlib import closing
from unittest.mock import patch

from backend import test_plans as fixtures
from backend.database import get_connection
from backend.plan_service import save_learning_plan
from backend.programming_review import parse_review, stored_review_details
from backend.programming_service import submit_programming


CODE = 'int length(Node *head) {\n    return head->next == NULL;\n}\n'


def issue(identifier='null-check', **changes):
    return {
        'id': identifier, 'location': 'length 中的解引用', 'line_start': 2, 'line_end': 2,
        'reason': 'head 为空时会解引用空指针。', 'hint': '先考虑空链表如何返回。',
        'verification_cases': [{'input': 'head = NULL', 'expected': '返回 0', 'reason': '检查空链表'}],
        **changes,
    }


def model_json(issues=None, checks=None, **changes):
    return json.dumps({
        'summary': '先检查空指针和计数逻辑。',
        'issues': [issue()] if issues is None else issues,
        'checks': [] if checks is None else checks, 'next_steps': ['补充空链表处理，然后自行验证。'], **changes,
    }, ensure_ascii=False)


class StructuredReviewParserTests(unittest.TestCase):
    def test_bounded_fields_and_source_excerpt_come_from_saved_code(self):
        excessive = [issue('same-id', reason='r' * 2000, hint='h' * 1400, location='l' * 200,
                           source_excerpt='MODEL INVENTED CODE',
                           verification_cases=[{'input': 'x' * 1100, 'expected': 'e' * 1100,
                                                'reason': 'r' * 600}] +
                           [{'input': 'NULL', 'expected': '0', 'reason': '空指针'}] * 4) for _ in range(10)]
        details = parse_review(model_json(issues=excessive, summary='s' * 1400,
                                         next_steps=['n' * 600] * 10, score=100), CODE)
        self.assertEqual(details['schema_version'], 1)
        self.assertEqual(len(details['summary']), 1200)
        self.assertIsNone(details['base_attempt_id'])
        self.assertIsNone(details['base_version'])
        self.assertEqual(details['previous_issues'], [])
        self.assertEqual(len(details['issues']), 8)
        self.assertEqual(len({item['id'] for item in details['issues']}), 8)
        self.assertEqual(len(details['next_steps']), 8)
        self.assertEqual(len(details['next_steps'][0]), 500)
        self.assertNotIn('score', details)
        for item in details['issues']:
            self.assertEqual(item['source_excerpt'], '    return head->next == NULL;')
            self.assertEqual(len(item['reason']), 1800)
            self.assertEqual(len(item['hint']), 1200)
            self.assertEqual(len(item['location']), 160)
            self.assertEqual(len(item['verification_cases']), 3)
            self.assertEqual(len(item['verification_cases'][0]['input']), 1000)
            self.assertEqual(len(item['verification_cases'][0]['expected']), 1000)
            self.assertEqual(len(item['verification_cases'][0]['reason']), 500)
        for start, end in [(0, 2), (2, 99), (3, 1), (True, 2), ('2', 2), (None, None)]:
            detail = parse_review(model_json(issues=[issue(line_start=start, line_end=end)]), CODE)['issues'][0]
            self.assertIsNone(detail['line_start'])
            self.assertIsNone(detail['line_end'])
            self.assertEqual(detail['source_excerpt'], '')

    def test_invalid_json_and_wrong_shapes_are_not_fabricated_into_structured_reviews(self):
        for raw in [None, '普通 Markdown 建议', '{broken', '[]', '{}', 'x' * 100001,
                    model_json(summary=[]), model_json(summary=' '), model_json(issues=['bad']),
                    model_json(issues=[issue(reason=[])]), model_json(issues=[issue(verification_cases={})]),
                    model_json(issues=[issue(verification_cases=['bad'])]),
                    model_json(next_steps={}), model_json(checks={})]:
            with self.subTest(raw=str(raw)[:80]):
                self.assertIsNone(parse_review(raw, CODE))
        wrapped = '```json\n' + model_json() + '\n```'
        self.assertIsNotNone(parse_review(wrapped, CODE))
        self.assertIsNone(stored_review_details('{broken'))
        self.assertIsNone(stored_review_details('{}'))
        self.assertEqual(stored_review_details(json.dumps(parse_review(wrapped, CODE))), parse_review(wrapped, CODE))

    def test_checks_only_track_source_ids_and_missing_or_invalid_claims_are_uncertain(self):
        base_details = parse_review(model_json(issues=[issue('first'), issue('second'), issue('third')]), CODE)
        base_details['issues'][0]['source_excerpt'] = 'Do not trust stored snippet either'
        base = {'id': 8, 'version': 2, 'code': CODE, 'review_details': base_details}
        checks = [
            {'issue_id': 'foreign', 'status': 'addressed', 'reason': '无来源'},
            {'issue_id': 'first', 'status': 'addressed', 'reason': '当前代码增加了空指针判断。'},
            {'issue_id': 'first', 'status': 'unresolved', 'reason': '重复结论'},
            {'issue_id': 'second', 'status': ['verified'], 'reason': '不支持的状态'},
        ]
        details = parse_review(model_json(issues=[], checks=checks, base_attempt_id=999), 'return 0;', base)
        self.assertEqual(details['base_attempt_id'], 8)
        self.assertEqual(details['base_version'], 2)
        self.assertEqual([item['issue_id'] for item in details['previous_issues']], ['first', 'second', 'third'])
        self.assertEqual([item['status'] for item in details['previous_issues']], ['addressed', 'uncertain', 'uncertain'])
        self.assertEqual(details['previous_issues'][0]['source_excerpt'], '    return head->next == NULL;')
        self.assertEqual(details['previous_issues'][0]['original_reason'], base_details['issues'][0]['reason'])
        self.assertEqual(parse_review(model_json(checks=checks), CODE)['previous_issues'], [])


class StructuredReviewApiTests(unittest.TestCase):
    login = fixtures.PlanPersistenceTests.login

    def setUp(self):
        for setting in (
            patch('dotenv.load_dotenv', return_value=False),
            patch.dict(os.environ, {'PYTHON_DOTENV_DISABLED': '1', 'LLM_API_KEY': 'isolated-test-key',
                                    'LLM_BASE_URL': 'http://127.0.0.1:1/v1'}),
        ):
            setting.start()
            self.addCleanup(setting.stop)
        fixtures.PlanPersistenceTests.setUp(self)

    def save(self, question_id='builtin:list-insert', student_id='1', code=CODE):
        return submit_programming(student_id, question_id, code, str(uuid.uuid4()))

    def review(self, attempt, raw=None, callback=None, headers=None):
        with patch('backend.programming_service.call_review_model',
                   side_effect=callback, return_value=raw if raw is not None else model_json()) as model:
            response = self.client.post(f"/api/programming/attempts/{attempt['id']}/review",
                                        headers=headers or self.headers, json={})
        return response, model

    def test_structured_review_is_saved_cached_and_has_no_grade_side_effects(self):
        saved = self.save()
        self.assertIsNone(saved['review_details'])
        def generate(prompt):
            material = json.loads(prompt.split('以下是待分析材料：\n')[1])
            self.assertEqual(material['学生代码'], CODE)
            self.assertNotIn('前版评阅', material)
            with closing(get_connection()) as conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.rollback()
            return model_json()
        response, model = self.review(saved, callback=generate)
        self.assertEqual(response.status_code, 200, response.text)
        reviewed = response.json()
        self.assertEqual(model.call_count, 1)
        self.assertEqual(reviewed['review_details']['issues'][0]['source_excerpt'], CODE.split('\n')[1])
        self.assertIn('未编译运行', reviewed['review'])
        self.assertTrue(reviewed['reviewed_at'])
        retry, model = self.review(saved, callback=AssertionError('Cached review must not call AI'))
        self.assertEqual(retry.json(), reviewed)
        self.assertEqual(model.call_count, 0)
        headers = self.login('student1', '111111')
        restored = self.client.get(f"/api/programming/attempts/{saved['id']}", headers=headers)
        self.assertEqual(restored.json(), reviewed)
        with closing(get_connection()) as conn:
            persisted = conn.execute('SELECT review_json FROM programming_attempts WHERE id=?', (saved['id'],)).fetchone()[0]
            self.assertEqual(json.loads(persisted), reviewed['review_details'])
            for table in ['quiz_attempts', 'quiz_answers', 'learning_tasks', 'student_profile']:
                self.assertEqual(conn.execute('SELECT count(*) FROM ' + table).fetchone()[0], 0)

    def test_previous_review_selection_is_same_owner_same_question_and_strictly_earlier(self):
        first = self.save()
        response, _ = self.review(first, raw=model_json(issues=[issue('first'), issue('second')]))
        self.assertEqual(response.status_code, 200, response.text)
        legacy = self.save(code='/* legacy version */\n' + CODE)
        self.review(legacy, raw='旧式 Markdown 静态建议')
        current = self.save(code='int length(Node *head) {\n    if (!head) return 0;\n    return 1;\n}\n')
        future = self.save()
        self.review(future, raw=model_json(issues=[issue('future-only')]))
        other_question = self.save('builtin:tree-postorder')
        self.review(other_question, raw=model_json(issues=[issue('another-question')]))
        other_owner = self.save(student_id='2')
        other_headers = self.login('student2', '222222')
        self.review(other_owner, raw=model_json(issues=[issue('another-owner')]), headers=other_headers)
        def generate(prompt):
            material = json.loads(prompt.split('以下是待分析材料：\n')[1])
            base = material['前版评阅']
            self.assertEqual(base['attempt_id'], first['id'])
            self.assertEqual(base['version'], 1)
            self.assertEqual(base['学生代码'], CODE)
            self.assertEqual([item['id'] for item in base['issues']], ['first', 'second'])
            return model_json(issues=[], checks=[
                {'issue_id': 'first', 'status': 'addressed', 'reason': '增加了空指针检查，仍需自行验证。'},
                {'issue_id': 'another-owner', 'status': 'addressed', 'reason': '越界来源应被忽略'},
            ])
        response, _ = self.review(current, callback=generate)
        self.assertEqual(response.status_code, 200, response.text)
        details = response.json()['review_details']
        self.assertEqual(details['base_attempt_id'], first['id'])
        self.assertEqual(details['base_version'], 1)
        self.assertEqual([item['status'] for item in details['previous_issues']], ['addressed', 'uncertain'])
        self.assertEqual(len(details['previous_issues']), 2)
        self.assertIn('仍需自行验证', response.json()['review'])

    def test_legacy_and_invalid_model_json_remain_readable_without_repeated_ai_calls(self):
        for raw in ['## 静态分析\n请检查空指针。', '{broken-json', '{"summary":"missing fields"}']:
            saved = self.save()
            response, _ = self.review(saved, raw=raw)
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()['review'], raw)
            self.assertIsNone(response.json()['review_details'])
            retry, model = self.review(saved, callback=AssertionError('Legacy cache must not call AI'))
            self.assertEqual(retry.json(), response.json())
            self.assertEqual(model.call_count, 0)
        with closing(get_connection()) as conn, conn:
            conn.execute('UPDATE programming_attempts SET review_json=? WHERE id=?', ('{corrupt', saved['id']))
        restored = self.client.get(f"/api/programming/attempts/{saved['id']}", headers=self.headers)
        self.assertEqual(restored.status_code, 200)
        self.assertIsNone(restored.json()['review_details'])

    def test_feedback_during_structured_review_preserves_code_and_rejects_writeback(self):
        snapshot = copy.deepcopy(fixtures.SNAPSHOT)
        snapshot['resources']['quiz']['questions'].append({
            'type': '编程题', 'question': '实现链表长度', 'answer': '参考实现', 'knowledge_point': '链表'})
        plan = save_learning_plan('1', '评阅保护测试', snapshot)
        saved = self.save(f'plan:{plan}:1')
        def generate(_):
            response = self.client.post('/api/questions/feedback', headers=self.headers,
                json={'plan_id': plan, 'question_index': 1, 'category': '答案有疑问'})
            self.assertEqual(response.status_code, 200, response.text)
            return model_json()
        response, _ = self.review(saved, callback=generate)
        self.assertEqual(response.status_code, 409)
        restored = self.client.get(f"/api/programming/attempts/{saved['id']}", headers=self.headers).json()
        self.assertEqual(restored['code'], CODE)
        self.assertIsNone(restored['review'])
        self.assertIsNone(restored['review_details'])
        self.assertIsNone(restored['reviewed_at'])


if __name__ == '__main__':
    unittest.main()
