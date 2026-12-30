"""Each bundle must work as the first and only install in a new home."""
import unittest

import clean_setup05 as clean
import engine_setup05 as setup


class CleanInstallTests(unittest.TestCase):
    def test_first_install_and_restart(self):
        exl = ({'ExLlamaV3 / TabbyAPI'}, {setup.EXL, setup.RECIPE, setup.TABBY})
        cases = {
            'qwen4-35b': ({'Caldera / Basalt'}, {setup.CAL}),
            'inkling-2-mini': ({'SaloQT / rdna4-amd-infer', 'llama.cpp'}, {setup.IE, 'src/llama.cpp'}),
            'gemma4-26b': ({'RDNA Boosts / llama.cpp'}, set()),  # build-llama fetches its own fork
            'nemotron-cascade-3-30b': ({'llama.cpp', 'Valinor'}, {'src/llama.cpp', 'src/valinor-'+setup.VAL_REV}),
            'qwen38-122b': ({'Strata'}, {'src/Strata', 'build/qwen38-engine'}),
            'muse-glimmer-30b': exl,
            'mistral5-nano-95b': exl,
        }
        self.assertEqual(cases.keys(), clean.downloads.PAIRS.keys())
        for key, (engines, archives) in cases.items():
            with self.subTest(model=key):
                result = clean.check(key)
                self.assertEqual(set(result['engines']), engines)
                targets = [p.rsplit('-', 1)[0] if p.startswith(('src/Strata-', 'src/llama.cpp-')) else p
                           for p in result['archives']]
                self.assertCountEqual(targets, archives)
                self.assertEqual(result['sdk'], key != 'qwen38-122b')
                self.assertEqual('patch' in result['prerequisites'], engines == exl[0])
                if key == 'qwen38-122b':
                    self.assertEqual(result['prerequisites'], ['python3.12', 'curl'])
