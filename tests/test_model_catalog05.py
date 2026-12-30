import json
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parent.parent/'runtime'
CATALOG = json.loads((ROOT / 'model_catalog05.json').read_text())
SPECS = json.loads((ROOT / '../rf-core/models.json').read_text())


class ModelCatalog(unittest.TestCase):
    def test_public_models_and_sources(self):
        counts = {'qwen4-35b': 1, 'inkling-2-mini': 4, 'gemma4-26b': 2,
                  'nemotron-cascade-3-30b': 3, 'qwen38-122b': 3,
                  'muse-glimmer-30b': 22, 'mistral5-nano-95b': 16}
        self.assertEqual(CATALOG.keys(), counts.keys())
        self.assertEqual(CATALOG.keys(), SPECS.keys())
        seen = set()
        for key, model in CATALOG.items():
            self.assertEqual(set(model), {'name', 'format', 'files'})
            self.assertTrue(model['name'].strip())
            self.assertEqual(model['format'], SPECS[key]['format'])
            self.assertEqual(len(model['files']), counts[key])
            weights = set(SPECS[key]['weights'])
            paths = {f['path'] for f in model['files']}
            if key in ('inkling-2-mini', 'qwen38-122b'):
                self.assertTrue(paths.isdisjoint(weights))
            else:
                self.assertTrue(weights <= paths)
            for f in model['files']:
                self.assertEqual(set(f), {'url', 'sha256', 'size', 'path'})
                self.assertRegex(f['url'], r'^https://huggingface\.co/[\w.-]+/[\w.-]+/resolve/[0-9a-f]{40}/[\w./-]+$')
                self.assertRegex(f['sha256'], r'^[0-9a-f]{64}$')
                self.assertIs(type(f['size']), int)
                self.assertGreater(f['size'], 0)
                path = Path(f['path'])
                self.assertFalse(path.is_absolute())
                self.assertNotIn('..', path.parts)
                self.assertEqual(path.parts[0], Path(next(iter(weights))).parts[0])
                self.assertEqual(path.name, f['url'].split('/')[-1])
                self.assertNotIn(path, seen)
                seen.add(path)

    def test_tsv_pins(self):
        sizes = dict(line.split() for line in (ROOT / 'download-sizes.tsv').read_text().splitlines())
        expected = set()
        for row in (ROOT / 'models.tsv').read_text().splitlines():
            group, digest, _, url = row.split('\t')
            if group in {'inkling', 'qwen4', 'gemma', 'qwen38', 'glimmer'}:
                expected.add((url, digest, int(sizes[digest])))
        actual = {(f['url'], f['sha256'], f['size']) for key, model in CATALOG.items()
                  if key not in ('nemotron-cascade-3-30b', 'mistral5-nano-95b')
                  for f in model['files']}
        self.assertEqual(actual, expected)

    def test_drafts_and_exl3(self):
        def paths(key):
            return {f['path'] for f in CATALOG[key]['files']}

        self.assertIn('Inkling-2-Mini/DSpark/mtp.safetensors', paths('inkling-2-mini'))
        for name in ('config.json', 'model.safetensors'):
            self.assertIn('Nemotron-Cascade-3-30B-A3B/DFlash2/' + name,
                          paths('nemotron-cascade-3-30b'))
        mistral = paths('mistral5-nano-95b')
        self.assertTrue(all('/EXL3/models/NemoChonk-Nano-95B-A7B-EXL3-SC2.60bpw/' in p
                            for p in mistral))
        for key in ('mistral5-nano-95b', 'muse-glimmer-30b'):
            folder = Path(SPECS[key]['weights'][0]).parent
            for name in ('config.json', 'tokenizer.json', 'chat_template.jinja',
                         'model.safetensors.index.json', 'quantization_config.json'):
                self.assertIn(str(folder / name), paths(key))
