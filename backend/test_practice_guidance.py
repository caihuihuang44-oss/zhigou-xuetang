"""Pure generator tests: no database connections, models, or environment reads."""
import ast
from copy import deepcopy
import json
import re
import unittest
from unittest.mock import Mock

from fastapi import HTTPException

from backend.practice_guidance import targeted_question
from backend.practice_service import variant_question
from backend.quiz_service import grade_question, strip_option_label


REASONS = ['概念不清', '代码看不懂', '粗心', '不确定']
POINTS = ['单链表插入', '单链表删除', '二叉树前序遍历', '二叉树中序遍历', '二叉树后序遍历', '冒泡排序']


class PracticeGuidanceTests(unittest.TestCase):
    def question(self, point, reason, seed=7, **extra):
        return targeted_question({'knowledge_point': point, **extra}, seed, reason, variant_question)[0]

    def assert_verified(self, question):
        options = question['options']
        self.assertEqual(len(options), 4)
        self.assertEqual(len(set(map(strip_option_label, options))), 4)
        self.assertEqual(options.count(question['answer']), 1)
        self.assertTrue(grade_question(question, question['answer'], 0)['is_correct'])
        self.assertFalse(grade_question(question, '', 0)['is_correct'])
        for index, option in enumerate(options):
            expected = option == question['answer']
            self.assertIs(grade_question(question, option, 0)['is_correct'], expected)
            self.assertIs(grade_question(question, chr(65 + index), 0)['is_correct'], expected)

    def test_all_reasons_families_and_seeds_are_unique_and_deterministic(self):
        for point in POINTS + ['二叉树遍历', '链表插入删除']:
            for reason in REASONS:
                for seed in range(30):
                    with self.subTest(point=point, reason=reason, seed=seed):
                        original = {'knowledge_point': point}
                        question, kind = targeted_question(original, seed, reason, variant_question)
                        self.assertEqual(kind, '规则校验变式')
                        self.assertEqual(question, self.question(point, reason, seed))
                        self.assertEqual(question['knowledge_point'], point)
                        self.assert_verified(question)
                        self.assertEqual(len(question['hints']), 2)
                        self.assertEqual(len(question['training']['steps']), 3)
                        self.assertEqual(set(question['training']), {'mode', 'title', 'goal', 'steps'})
                        guidance = json.dumps([question['training'], question['hints']], ensure_ascii=False)
                        self.assertNotIn(question['analysis'], guidance)
                        if reason != '不确定':
                            self.assertNotIn(question['answer'], guidance)

    def test_reasons_change_actual_task_and_hints(self):
        for point in POINTS:
            questions = [self.question(point, reason) for reason in REASONS]
            self.assertEqual(len({item['question'] for item in questions}), 4)
            self.assertEqual(len({tuple(item['hints']) for item in questions}), 4)
            self.assertEqual([item['training']['mode'] for item in questions], ['concept', 'trace', 'check', 'review'])
            self.assertIn('```', questions[1]['question'])

    def test_unknown_reason_is_rejected(self):
        with self.assertRaises(ValueError):
            self.question('单链表插入', '客户端猜测')

    def test_only_uncertain_uses_factory_and_never_mutates_source(self):
        original = {'knowledge_point': '单链表插入', 'options': ['old'], 'other': {'items': [1]}}
        snapshot = deepcopy(original)
        factory = Mock(side_effect=variant_question)
        for reason in REASONS:
            result, _ = targeted_question(original, 42, reason, factory)
            result['training']['steps'].append('changed')
            self.assertEqual(original, snapshot)
        self.assertEqual(factory.call_count, 1)
        called_source, called_seed = factory.call_args.args
        self.assertIsNot(called_source, original)
        self.assertEqual(called_seed, 42)

    def test_factory_mutation_does_not_change_original(self):
        original = {'knowledge_point': '单链表插入', 'extra': {'items': [1]}}
        snapshot = deepcopy(original)

        def mutating_factory(source, seed):
            source['extra']['items'].append(2)
            return variant_question(source, seed)

        targeted_question(original, 1, '不确定', mutating_factory)
        self.assertEqual(original, snapshot)

    def test_precise_operation_and_traversal_order_survive_broad_point(self):
        for reason in REASONS:
            deletion = self.question('链表插入删除', reason, question='从单链表中删除指定节点')
            self.assertIn('删除', deletion['question'])
            self.assertNotIn('插入', deletion['question'])
            for order in ('前序', '中序', '后序'):
                tree = self.question('二叉树遍历', reason, question=f'求二叉树的{order}遍历序列')
                self.assertIn(order, tree['question'])
                self.assertEqual(tree['knowledge_point'], '二叉树遍历')
            bubble = self.question('排序算法', reason, question='求冒泡排序第一轮的结果')
            self.assertIn('冒泡', bubble['question'])

    def test_unsupported_topics_keep_original_without_factory_or_mutation(self):
        unsupported = [
            ('排序算法', '快速排序第一轮如何划分？'), ('排序算法', ''),
            ('链表反转', '反转单链表'), ('双向链表删除', '如何删除双向链表节点？'),
            ('循环链表插入', '如何插入循环链表节点？'), ('静态链表插入', '如何分配游标？'),
            ('链表', '如何查找第 k 个节点？'), ('图的遍历', '深度优先遍历结果是什么？'),
            ('树的遍历', '求树的遍历结果'), ('二叉树层序遍历', '按层访问二叉树'),
            ('二叉树遍历', '由前序与中序遍历重建二叉树'),
            ('中序线索二叉树遍历', '如何利用线索？'),
            ('冒泡排序', '降序排序一轮'), ('冒泡排序', '从右到左比较一轮'),
        ]
        factory = Mock(side_effect=AssertionError('Unsupported topic must not use the factory'))
        for point, stem in unsupported:
            for reason in REASONS:
                original = {'knowledge_point': point, 'question': stem, 'type': '简答题',
                            'answer': '原答案', 'analysis': '原解析', 'options': [], 'custom': {'items': [1]}}
                snapshot = deepcopy(original)
                result, kind = targeted_question(original, 0, reason, factory)
                with self.subTest(point=point, stem=stem, reason=reason):
                    self.assertEqual(kind, '原题复练')
                    self.assertEqual({key: result[key] for key in original}, original)
                    result['custom']['items'].append(2)
                    self.assertEqual(original, snapshot)
        factory.assert_not_called()

    def test_insertion_and_deletion_code_results_match_real_pointer_updates(self):
        for seed in range(30):
            insert = self.question('单链表插入', '代码看不懂', seed)
            a, b, c = map(int, re.search(r'p\((\d+)\) → t\((\d+)\) → NULL，另有新节点 s\((\d+)\)', insert['question']).groups())
            tail = {'value': b, 'next': None}
            predecessor = {'value': a, 'next': tail}
            new_node = {'value': c, 'next': None}
            new_node['next'] = predecessor['next']
            predecessor['next'] = new_node
            values, node = [], predecessor
            while node is not None:
                values.append(node['value'])
                node = node['next']
            self.assertEqual(insert['answer'], ' → '.join(map(str, values)) + ' → NULL')

            delete = self.question('单链表删除', '代码看不懂', seed)
            a, b, c = map(int, re.search(r'p\((\d+)\) → q\((\d+)\) → r\((\d+)\)', delete['question']).groups())
            tail = {'value': c, 'next': None}
            removed = {'value': b, 'next': tail}
            predecessor = {'value': a, 'next': removed}
            predecessor['next'] = removed['next']
            removed = None
            self.assertEqual(delete['answer'], f"{predecessor['value']} → {predecessor['next']['value']} → NULL")

    def test_tree_sequences_match_independent_recursive_traversal(self):
        def traverse(node, tree, order):
            if node is None:
                return ''
            left, right = tree[node]
            if order == '前序':
                return node + traverse(left, tree, order) + traverse(right, tree, order)
            if order == '中序':
                return traverse(left, tree, order) + node + traverse(right, tree, order)
            return traverse(left, tree, order) + traverse(right, tree, order) + node

        for order in ('前序', '中序', '后序'):
            for seed in range(20):
                question = self.question('二叉树' + order + '遍历', '代码看不懂', seed)
                root, left, right, parent, ll, lr = re.search(
                    r'根为 ([A-Z])，左右孩子分别为 ([A-Z])、([A-Z])；([A-Z]) 的左右孩子分别为 ([A-Z])、([A-Z])', question['question']).groups()
                self.assertEqual(parent, left)
                tree = {root: (left, right), left: (ll, lr), right: (None, None), ll: (None, None), lr: (None, None)}
                self.assertEqual(question['answer'], traverse(root, tree, order))
                code = question['question'].split('```python\n')[1].split('\n```')[0]
                # Execute only our internally generated, fixed-template code.
                namespace = {'tree': tree}
                exec(code, namespace)
                self.assertEqual(''.join(namespace['output']), question['answer'])

                boundary = self.question('二叉树' + order + '遍历', '粗心', seed)
                root, right, parent, left, leaf = re.search(
                    r'根为 ([A-Z])，它没有左孩子、只有右孩子 ([A-Z])；([A-Z]) 只有左孩子 ([A-Z])；([A-Z]) 是叶子', boundary['question']).groups()
                self.assertEqual(parent, right)
                self.assertEqual(leaf, left)
                tree = {root: (None, right), right: (left, None), left: (None, None)}
                self.assertEqual(boundary['answer'], traverse(root, tree, order))

    def test_bubble_trace_stops_after_two_real_comparisons(self):
        for seed in range(40):
            question = self.question('冒泡排序', '代码看不懂', seed)
            values = ast.literal_eval(re.search(r'a = (\[[\d, ]+\])', question['question'])[1])
            expected = values[:]
            for index in (0, 1):
                if expected[index] > expected[index + 1]:
                    expected[index], expected[index + 1] = expected[index + 1], expected[index]
            self.assertEqual(question['answer'], ', '.join(map(str, expected)))
            self.assertEqual(expected[3:], values[3:])

    def test_boundary_questions_cover_valid_and_invalid_edges(self):
        insert = self.question('单链表插入', '粗心')
        self.assertEqual(insert['answer'], 'p != NULL')
        self.assertIn('允许尾部插入', insert['question'])
        delete = self.question('单链表删除', '粗心')
        self.assertEqual(delete['answer'], 'p != NULL && p->next != NULL')
        self.assertIn('允许删除末节点', delete['question'])
        bubble = self.question('冒泡排序', '粗心')
        self.assertEqual(bubble['answer'], 'len(a) - 1')
        for length in range(2, 10):
            visited = [(index, index + 1) for index in range(length - 1)]
            self.assertEqual(visited[-1], (length - 2, length - 1))
            self.assertTrue(all(0 <= left < right < length for left, right in visited))

    def test_invalid_factory_choices_are_rejected_by_production_validation(self):
        fixtures = [
            {'options': ['A', 'A', 'B', 'C'], 'answer': 'A'},
            {'options': ['A. 重复', 'B. 重复', 'C. 其他', 'D. 最后'], 'answer': 'A. 重复'},
            {'options': ['甲', '乙', '丙', '丁'], 'answer': '没有这个选项'},
        ]
        for fields in fixtures:
            factory = Mock(return_value=({'type': '选择题', 'question': '示例', **fields}, '规则校验变式'))
            with self.assertRaises(HTTPException) as caught:
                targeted_question({'knowledge_point': '单链表插入'}, 0, '不确定', factory)
            self.assertEqual(caught.exception.status_code, 500)


if __name__ == '__main__':
    unittest.main()
