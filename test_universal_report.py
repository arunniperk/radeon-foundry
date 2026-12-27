import json, tempfile, unittest
from pathlib import Path
from universal_report import report

class UniversalTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        folder=self.folder=Path(tmp.name);self.log=folder/'series.log'
        lines=[str(folder)]
        for i,key in enumerate(('stock','stage1','stage2','stage2','stage1','stock')):
            speed={'stock':173,'stage1':181,'stage2':191}[key]
            rows=[dict(task=str(k),check=True) for k in range(7)]
            rows.extend(dict(task=k,tokens=1024,decode_tok_s=speed) for k in ('adventure','sqlite'))
            p=folder/f'{i}.json';p.write_text(json.dumps(dict(results=rows)))
            (folder/f'{i}-sensors.json').write_text('[[234,55,76,80]]')
            lines.append(f'{key} 0 0 0 15542 {p}')
        self.log.write_text('\n'.join(lines))

    def test_two_controls(self):
        data=report(self.log)
        self.assertFalse(data['stage1']['preliminary_pass'])
        self.assertTrue(data['stage2']['preliminary_pass'])

    def test_heat(self):
        (self.folder/'2-sensors.json').write_text('[[221,64,100,82]]')
        with self.assertRaises(ValueError):report(self.log)

    def test_incomplete(self):
        (self.folder/'1.guard').touch()
        with self.assertRaises(ValueError):report(self.log)
