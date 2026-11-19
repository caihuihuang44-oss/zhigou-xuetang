"""Catalog stages preserve their C contracts and trusted server-side judge mapping."""
import unittest

from backend.programming_questions import builtin_questions, curriculum_metadata, normalize_programming_question, staged_questions


class ProgrammingCurriculumTests(unittest.TestCase):
    def test_original_four_ids_stay_stable_and_eight_guided_stages_are_added(self):
        independent = builtin_questions()
        self.assertEqual([item['id'] for item in independent], [
            'builtin:list-insert', 'builtin:list-delete', 'builtin:tree-postorder', 'builtin:bubble-sort',
        ])
        guided = staged_questions()
        self.assertEqual(len(guided), 8)
        all_questions = independent + guided
        self.assertEqual(len({item['id'] for item in all_questions}), 12)
        for base in independent:
            stages = sorted((item for item in all_questions if item['topic_id'] == base['topic_id']),
                            key=lambda item: item['stage_order'])
            self.assertEqual([item['stage'] for item in stages], ['completion', 'debug', 'implementation'])
            self.assertEqual([item['stage_label'] for item in stages], ['补全代码', '找错改错', '独立实现'])
            self.assertEqual([item['stage_order'] for item in stages], [1, 2, 3])
            self.assertTrue(all(item['judge_key'] == base['topic_id'] for item in stages))

    def test_guided_exercises_preserve_reference_contract_examples_and_language(self):
        independent = {item['topic_id']: item for item in builtin_questions()}
        for item in staged_questions():
            base = independent[item['topic_id']]
            with self.subTest(question=item['id']):
                self.assertEqual(item['language'], 'C')
                self.assertEqual(item['type'], '编程题')
                self.assertEqual(item['answer'], base['answer'])
                self.assertEqual(item['examples'], base['examples'])
                self.assertEqual(item['knowledge_point'], base['knowledge_point'])
                self.assertEqual(item['requirements'][3:], base['requirements'])
                self.assertIn(base['question'], item['question'])
                self.assertEqual(item['checklist'], base['checklist'])
                self.assertNotEqual(item['starter_code'], item['answer'])

    def test_each_guided_exercise_gives_three_steps_and_keeps_the_full_function_interface(self):
        signatures = {
            'list-insert': 'int list_insert(Node *head, size_t pos, int value)',
            'list-delete': 'int list_delete(Node *head, size_t pos, int *removed)',
            'tree-postorder': 'void postorder(const TreeNode *root, void (*visit)(int))',
            'bubble-sort': 'void bubble_sort(int *a, size_t n)',
        }
        for item in staged_questions():
            with self.subTest(question=item['id']):
                self.assertIn(signatures[item['topic_id']], item['starter_code'])
                self.assertTrue(item['starter_code'].startswith('#include'))
                self.assertEqual(item['source'], '分阶段训练题')
                self.assertIn(item['stage_label'], item['title'])
                self.assertTrue(all(item['requirements'][i].startswith(f'第 {i + 1} 步：') for i in range(3)))
                self.assertNotIn('???', item['starter_code'])
                self.assertNotIn('__TODO__', item['starter_code'])
                if item['stage'] == 'completion':
                    self.assertIn('/* TODO', item['starter_code'])
                else:
                    self.assertNotIn('TODO', item['starter_code'])

    def test_catalog_mutations_do_not_leak_across_stages_or_future_calls(self):
        first = staged_questions()
        original_example = first[1]['examples'][0]['output']
        first[0]['examples'][0]['output'] = 'changed output'
        first[0]['requirements'][0] = 'changed step'
        first[0]['stage'] = 'untrusted'
        self.assertEqual(first[1]['examples'][0]['output'], original_example)
        fresh = staged_questions()[0]
        self.assertNotEqual(fresh['examples'][0]['output'], 'changed output')
        self.assertNotEqual(fresh['requirements'][0], 'changed step')
        self.assertEqual(fresh['stage'], 'completion')
        self.assertEqual(builtin_questions()[0]['examples'][0]['output'], original_example)

    def test_plan_and_unknown_ids_cannot_self_assign_judge_or_stage_metadata(self):
        injected = {'type': '编程题', 'question': 'x', 'judge_key': 'arbitrary-command',
                    'topic_id': 'list-insert', 'stage': 'debug', 'stage_label': '自定义', 'stage_order': 99}
        metadata = ('judge_key', 'topic_id', 'stage', 'stage_label', 'stage_order')
        for identifier in ['plan:1:0', 'builtin:unknown', 'training:list-insert:implementation',
                           'training:list-insert:unknown', 'training:list-insert:debug:extra']:
            with self.subTest(identifier=identifier):
                self.assertEqual(curriculum_metadata(identifier), {})
                normalized = normalize_programming_question(injected, identifier)
                self.assertTrue(all(key not in normalized for key in metadata))
        normalized = normalize_programming_question(injected, 'training:list-insert:debug')
        self.assertEqual(normalized['judge_key'], 'list-insert')
        self.assertEqual(normalized['stage_order'], 2)
        self.assertEqual(normalized['stage_label'], '找错改错')

    def test_normalization_restores_only_known_metadata_for_saved_catalog_questions(self):
        for item in builtin_questions() + staged_questions():
            restored = normalize_programming_question(item, item['id'], item['source'])
            self.assertEqual(restored, item)


if __name__ == '__main__':
    unittest.main()
