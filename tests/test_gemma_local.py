import unittest
from unittest.mock import Mock, call, patch
from gemma_local import template, visible, wait_for_idle, output_limit, profile, ranking


class GemmaPrompt(unittest.TestCase):
    def test_ranked(self):
        self.assertEqual(profile(['--ranked']), ('13824',800,'3072'))
        row = ' '.join(map(str,range(128)))+'\n'
        path = Mock()
        path.read_text.return_value = row*30
        self.assertEqual(ranking(path), str(path))
        for bad in [row*29, (row*30).replace('126 127','126 126',1)]:
            path.read_text.return_value = bad
            with self.assertRaises(ValueError): ranking(path)
    def test_profiles(self):
        self.assertEqual(profile([]), ('13824',800,'3072'))
        self.assertEqual(profile(['--low-vram']), ('13600',950,'3072'))
        with self.assertRaises(ValueError): profile(['--force'])
    def test_generation_budget(self):
        self.assertEqual(output_limit('7680'), 7680)
        for value in ('0', '7681', '3.5'):
            with self.assertRaises(ValueError): output_limit(value)

    def test_release_then_start(self):
        check = Mock(side_effect=[False, True])
        with patch('gemma_local.time.sleep') as pause:
            wait_for_idle(check)
        pause.assert_called_once_with(.25)
        self.assertEqual(check.call_args_list, [call(800, wait=True)]*2)

    def test_release_timeout(self):
        check = Mock(side_effect=[False, ValueError('still busy')])
        with patch('gemma_local.time.monotonic', side_effect=[0, 1, 45]), patch('gemma_local.time.sleep'):
            with self.assertRaises(ValueError): wait_for_idle(check)
        self.assertEqual(check.call_args, call(800, wait=False))

    def test_thinking(self):
        self.assertIn('<|think|>', template('What is 7 × 16?'))
        self.assertEqual(visible('<|channel>thought\nworking<channel|>112<turn|>'), '112')

    def test_incomplete(self):
        for text in ['partial', '<|channel>thought\nworking<turn|>', '<channel|><turn|>']:
            with self.assertRaises(ValueError):
                visible(text)

    def test_input_limits(self):
        for text in ['  ', 'a\0b', 'a'*32769]:
            with self.assertRaises(ValueError):
                template(text)
