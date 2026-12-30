"""Exercise runtime placement with stand-ins, without a GPU or model files."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

class LongAgent(unittest.TestCase):
    def test_qwen_prompt_chunk(self):
        with tempfile.TemporaryDirectory() as root:
            base=Path(root)
            (base/'gpu_devices.py').write_text('print(0)')
            shutil.copy(Path(__file__).resolve().parents[1]/'runtime/run.sh',base)
            stub=base/'tools/native-python/bin/python'
            stub.parent.mkdir(parents=True)
            stub.write_text('#!/bin/bash\necho "$@"\n')
            stub.chmod(0o700)
            for ctx,override,want in [(32768,'',None),(65536,'','1024'),(131072,'','1024'),(131072,'2048','2048')]:
                args=subprocess.check_output(['bash','run.sh','qwen4'],cwd=base,text=True,
                    env=dict(PATH='/usr/bin:/bin',STQ_CTX=str(ctx),STQ_PREFILL=override)).split()
                self.assertEqual(args[args.index('--max-context')+1],str(ctx))
                self.assertEqual(args[args.index('--prefill')+1] if '--prefill' in args else None,want)

    def test_gemma_agent_placement(self):
        with tempfile.TemporaryDirectory() as root:
            base=Path(root)
            (base/"gpu_devices.py").write_text("print(0)")
            shutil.copy(Path(__file__).resolve().parents[1]/'runtime/run.sh',base)
            for f in ('tools/native-python/bin/python','build/nemo-hip/bin/llama-server','build/boost-hip/bin/llama-server'):
                p=base/f
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text('''#!/bin/bash
if [[ $1 == --list-devices ]]; then echo 'ROCm0: AMD Radeon RX 9070 XT'; exit; fi
echo "$0 $*"
''')
                p.chmod(0o700)
            for ctx,expected in [(32768,None),(65536,14),(131072,14),(262144,22)]:
                env=dict(os.environ,GEMMA_CTX=str(ctx),GEMMA_MTP='0',GEMMA_ENGINE='boosts')
                args=subprocess.check_output(['bash','run.sh','gemma'],cwd=base,env=env,text=True).split()
                self.assertEqual(args[args.index('-c')+1],str(ctx))
                if expected:
                    self.assertIn('nemo-hip',args[0]);self.assertIn('--jinja',args)
                    self.assertEqual(args[args.index('--n-cpu-moe')+1],str(expected))
                else:
                    self.assertIn('boost-hip',args[0]);self.assertNotIn('--n-cpu-moe',args)
