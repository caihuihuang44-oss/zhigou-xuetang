import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from backend.animation_trace import animation_trace, TOPICS, recommended_topic
from backend.resource_generator import generate_animation


class AnimationTests(unittest.TestCase):
    def test_traversal_order_and_stack(self):
        for topic, order in [('tree-preorder', 'ABDEC'), ('tree-inorder', 'DBEAC'), ('tree-postorder', 'DEBCA')]:
            trace = animation_trace(topic)
            self.assertEqual(''.join(trace['steps'][-1]['output']), order)
            self.assertEqual(trace['steps'][-1]['stack'], [])
            for step in trace['steps']:
                self.assertEqual(len(step['output']), len(set(step['output'])))
                self.assertEqual(len(step['stack']), len(set(step['stack'])))

    def test_pointer_mutations_preserve_successor_until_relink(self):
        insert = animation_trace('list-insert')['steps']
        self.assertIn(['a', 'b'], insert[2]['edges'])
        self.assertIn(['s', 'b'], insert[2]['edges'])
        self.assertNotIn(['a', 'b'], insert[-1]['edges'])
        self.assertIn(['a', 's'], insert[-1]['edges'])
        delete = animation_trace('list-delete')['steps']
        self.assertIn('b', [n['id'] for n in delete[2]['nodes']])
        self.assertIn(['a', 'c'], delete[2]['edges'])
        self.assertNotIn('b', [n['id'] for n in delete[-1]['nodes']])

    def test_sort_snapshots_and_edge_integrity(self):
        trace = animation_trace('bubble-sort')
        self.assertEqual(trace['steps'][-1]['output'], ['1', '2', '4', '5', '8'])
        self.assertEqual([n['label'] for n in trace['steps'][0]['nodes']], ['5', '1', '4', '2', '8'])
        for topic in TOPICS:
            for step in animation_trace(topic)['steps']:
                ids = {n['id'] for n in step['nodes']}
                self.assertTrue(set(step['active']) <= ids)
                self.assertTrue(all(a in ids and b in ids for a, b in step['edges']))
        self.assertEqual(recommended_topic({'weak_points': ['排序']}, None), 'bubble-sort')
        with self.assertRaises(ValueError):
            animation_trace('unknown')

    def test_gif_uses_all_trace_frames(self):
        with tempfile.TemporaryDirectory() as directory, patch('backend.resource_generator.ANIMATION_DIR', Path(directory)):
            for topic in TOPICS:
                path = generate_animation('test', {}, None, topic)
                with Image.open(path) as gif:
                    self.assertEqual(gif.n_frames, len(animation_trace(topic)['steps']))
                    self.assertEqual(gif.size, (960, 680))
                    self.assertEqual(gif.info['duration'], 1500)
