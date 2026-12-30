import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import cascade


class Cascade(unittest.TestCase):
    def test_placement(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            with (root / cascade.FILE).open('wb') as model:
                model.truncate(cascade.SIZE)
            for k,n in [(32,16),(64,18),(128,22),(256,28)]:
                for idle,extra in [(800,0),(1200,4)]:
                    args=cascade.command(k*1024,idle,root)
                    self.assertEqual(args[args.index('--fit-target')+1],'1536')
                    self.assertEqual(args[args.index('--n-cpu-moe')+1],str(n+extra))
                    self.assertEqual(args[args.index('-c')+1],str(k*1024))
                    self.assertIn('IQ4_XS',args[args.index('-m')+1])

    def test_missing_or_short(self):
        with TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaises(FileNotFoundError):cascade.command(32768,800,root)
            (root / cascade.FILE).touch()
            with self.assertRaises(ValueError):cascade.command(32768,800,root)
