import unittest
import tempfile
import json
from pathlib import Path
from dense_trial import changes, apply
from dense_report import compare, report


def sample(rate):
    return [dict(task={5:'sqlite', 8:'adventure'}.get(i, str(i)), tokens=1024,
                 decode_tok_s=rate, check=i != 8, response={'content':str(i)}) for i in range(9)]


class DenseTests(unittest.TestCase):
    def test_only_stq_groups(self):
        native = 'v_.nat_xq_, v_.hit_scratch_, dst_buf, cs, gy);'
        text = '(const float*) ' + native + '\n' + native
        self.assertEqual(apply(text,'groups32').splitlines()[1], native)

    def test_reverse(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root/'reverse.log'
            lines = [tmp]
            for i, key in enumerate((1,0)):
                path = root/f'{i}.json'
                path.write_text(json.dumps(dict(results=sample(170+key*14))))
                (root/f'{i}-sensors.json').write_text('[[220,65,91,88]]')
                lines.append(f'{key} 0 0 0 14500 {path}')
            log.write_text('\n'.join(lines))
            self.assertTrue(report(log)['qualify'])
            log.write_text('\n'.join([tmp,lines[1],lines[1]]))
            with self.assertRaises(ValueError):
                report(log)

    def test_single_change(self):
        source = '\n'.join(dict.fromkeys(old for old, _ in changes.values()))
        for name, (old, new) in changes.items():
            self.assertEqual(apply(source, name), source.replace(old, new))
            with self.assertRaises(ValueError):
                apply(source+source, name)

    def test_dual_gate(self):
        self.assertTrue(compare([sample(170), sample(184)])['qualify'])
        self.assertTrue(compare([sample(180), sample(184)])['qualify'])
        self.assertFalse(compare([sample(160), sample(177)])['qualify'])

    def test_retention_threshold(self):
        self.assertEqual(compare([sample(100), sample(102)])['keep'], [])
        b = sample(100)
        b[5]['decode_tok_s'] = 102.001
        self.assertEqual(compare([sample(100), b])['keep'], ['sqlite'])

    def test_answer_change(self):
        b = sample(200)
        b[6]['response']['content'] = 'different'
        self.assertFalse(compare([sample(170), b])['qualify'])
        b[6]['check'] = False
        with self.assertRaises(ValueError):
            compare([sample(170), b])
