import json
import unittest
from backend.profile_evolution import build_profile_evolution


def attempt(id, correct, point='链表插入删除', plan=1):
    return {'id': id, 'plan_id': plan, 'create_time': '2026-10-04 10:00:00',
            'result_json': json.dumps({'answers': [
                {'knowledge_point': point, 'gradable': value is not None, 'is_correct': value}
                for value in correct]})}


class ProfileEvolutionTests(unittest.TestCase):
    def test_repeated_practice_changes_latest_evidence_without_erasing_history(self):
        data = build_profile_evolution([attempt(2, [True, False]), attempt(1, [False, False])])
        topic = data['topics'][0]
        self.assertEqual(data['version'], 2)
        self.assertEqual(topic['latest']['score'], 50)
        self.assertEqual(topic['previous']['score'], 0)
        self.assertEqual(topic['delta'], 50)
        self.assertEqual(topic['state'], '回练有进展')
        self.assertEqual(topic['total'], 4)
        self.assertEqual(data['review_points'], ['链表插入删除'])
        self.assertEqual(data['timeline'][0]['attempt_id'], 2)
        data = build_profile_evolution([attempt(1, [False]), attempt(2, [True])])
        self.assertEqual(data['review_points'], [])
        self.assertEqual(data['topics'][0]['state'], '回练有进展')

    def test_different_plans_are_not_compared_and_unassessed_points_are_retained(self):
        data = build_profile_evolution([attempt(1, [False]), attempt(2, [True], plan=2),
                                        attempt(3, [True], point='二叉树遍历')])
        topic = next(t for t in data['topics'] if t['name'] == '链表插入删除')
        self.assertIsNone(topic['delta'])
        self.assertIsNone(topic['previous'])
        self.assertEqual(topic['latest']['attempt_id'], 2)

    def test_variant_is_not_compared_as_the_same_question_set(self):
        original=attempt(1,[False])
        variant=attempt(2,[True])
        variant['practice_id']=7
        data=build_profile_evolution([original,variant])
        self.assertIsNone(data['topics'][0]['previous'])
        self.assertIsNone(data['topics'][0]['delta'])
        self.assertEqual(data['timeline'][0]['practice_id'],7)

    def test_manual_answers_do_not_clear_weakness_and_legacy_rows_are_not_scored(self):
        rows = [attempt(1, [False]), attempt(2, [None]),
                {'id':3,'result_json':None}, {'id':4,'result_json':'broken'}]
        data = build_profile_evolution(rows)
        self.assertEqual(data['version'], 2)
        self.assertEqual(data['legacy_attempts'], 2)
        self.assertEqual(data['topics'][0]['latest']['score'], 0)
        self.assertEqual(data['topics'][0]['latest_activity']['pending'], 1)
        self.assertEqual(data['review_points'], ['链表插入删除'])
        self.assertIsNone(data['latest']['score'])
        self.assertEqual(build_profile_evolution([])['version'], 0)

    def test_timeline_is_bounded_without_losing_accumulated_counts(self):
        data = build_profile_evolution([attempt(i, [True]) for i in range(1, 13)])
        self.assertEqual(len(data['timeline']), 8)
        self.assertEqual(data['version'], 12)
        self.assertEqual(data['topics'][0]['total'], 12)
