"""Orchestrate private trials. Only compare complete, validated results."""
import json
import os
from pathlib import Path
import subprocess
import time

from adaptive import backends, profiles, smaller
from board_watch import Board, SafetyStop
from community_test import select, fingerprint
from compatibility import public_report, ram_mib
from stability import AllocationFailure, measure
import fetch
import gpu_devices


def eligible(row):
    return (row['exact_number'] and row['recall']['recall'] and row['recall_final']['recall']
            and row['consistent']==row['completions'] and not any(row['trends'].get(k) for k in
                ('possible_leak','slowdown','possible_throttling')))


def attempt(card,board,server,config,folder,report,seconds):
    for retry in range(2):
        log=folder/f"trial-{len(report['attempts'])+1}.log"
        try:
            row=measure(card,board,server,config,log,seconds)
        except SafetyStop:
            raise
        except (RuntimeError,OSError,ValueError) as exc:
            report['attempts'].append(dict(config=config,error=type(exc).__name__))
            if retry or 'placement' in str(exc) or 'Unexpected' in str(exc):
                return
            if isinstance(exc,AllocationFailure):
                config=smaller(config,ram_mib())
                if config is None:
                    return
            continue
        row['eligible']=eligible(row)
        report['attempts'].append(row)
        print(config, row['median_decode_tps'], 'tokens/s', 'validated' if row['eligible'] else 'diagnostic only',flush=True)
        return row


def run(cards,args):
    if len(cards)!=1 or os.getenv('HSA_OVERRIDE_GFX_VERSION'):
        raise SystemExit('Adaptive tests require one AMD GPU without architecture overrides.')
    card=select(cards,bool(args.server or args.vulkan_server),0)
    shared=args.shared or card['gfx'] in ('gfx90c','gfx1035','gfx1036','gfx1103','gfx1150','gfx1151','gfx1152','gfx1153')
    mobile=args.mobile or any(Path('/sys/class/power_supply').glob('BAT*'))
    try:
        configs=profiles(card,args.model,shared,mobile,ram_mib())
        board=Board(card)
        board.sample()
    except (SafetyStop,ValueError) as exc:
        raise SystemExit(str(exc))
    if gpu_devices.reference(card) and args.backend!='vulkan':
        os.environ['ROCR_VISIBLE_DEVICES']=gpu_devices.hip_id()
    servers=backends(card,args)
    key=configs[0]['model']
    (model,digest,_),=fetch.records('reference',key)
    if not model.is_file() and not args.offline:
        subprocess.run(['./setup.sh','downloads',key],check=True)
    if not fetch.valid(model,digest):
        raise SystemExit('Missing or corrupt reference model: '+key)
    folder=Path('logs')/f'community-{time.time_ns()}'
    folder.mkdir(parents=True,mode=0o700)
    print('Private directory:',folder,flush=True)
    report=dict(protocol='rf-adaptive-v1',tier=args.tier,hardware=public_report(card),shared=shared,
                mobile=mobile,model=key,model_sha256=digest,attempts=[],status='interrupted',
                engine_sha256={k:fingerprint(v) for k,v in servers.items()})
    minutes=(args.minutes or 15) if args.tier=='stability' else 0
    report['requested_minutes']=minutes
    try:
        valid=[]
        for device,server in servers.items():
            for cfg in configs:
                row=attempt(card,board,server,dict(cfg,device=device),folder,report,0)
                if row and row['eligible']:
                    valid.append(row)
        if not valid:
            report['status']='no validated profile'
            raise SystemExit('No validated profile. Inspect the private report.')
        # Prefer the full requested context over an OOM recovery at 2K.
        best=max(valid,key=lambda r:(r['config']['context'],r['median_decode_tps']))
        config=best['config']
        if minutes:
            print('Starting',minutes,'minutes:',config,flush=True)
            best=attempt(card,board,servers[config['device']],config,folder,report,minutes*60)
            if not best or not best['eligible']:
                report['status']='stability failed'
                raise SystemExit('Stability failed; no recommendation.')
        report.update(status='passed',selected=best['config'],median_decode_tps=best['median_decode_tps'])
    except SafetyStop as exc:
        report['status']='safety stop'
        report['reason']=str(exc) if str(exc).isascii() and '/' not in str(exc) else 'Board sensor or temperature guard'
        raise SystemExit(str(exc))
    finally:
        (folder/'report.json').write_text(json.dumps(report,indent=2)+'\n')
        summary=f"## {args.tier} · {key} · {card['gfx']}\n\nStatus: {report['status']}. Adaptive results are separate from fixed scores.\n\n"
        for row in report['attempts']:
            summary+=f"- `{row['config']}`: {row.get('error',str(row.get('median_decode_tps'))+' tokens/s')}; validated: {row.get('eligible',False)}\n"
        if 'selected' in report:
            summary+=f"\nSelected: `{report['selected']}` · {report['median_decode_tps']} tokens/s.\n"
        (folder/'report.md').write_text(summary)
        print(report['status'],folder/'report.json')
