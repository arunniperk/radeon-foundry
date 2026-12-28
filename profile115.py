"""Audit completed 115% pairs and preserve workload-specific gains."""
from pathlib import Path
import json
import re
import hashlib
from combo_report import report

ROOT=Path(__file__).resolve().parents[2]/'Profiles/B'


def evidence(path):
    record=report(path)
    meta,_=json.JSONDecoder().raw_decode(path.read_text())
    for variant,digest in meta.get('binaries',{}).items():
        if hashlib.sha256((ROOT/'kernels'/variant/'basalt').read_bytes()).hexdigest()!=digest:
            raise ValueError(f'Changed binary: {variant}')
    dest=Path(meta['output'])
    folder,*runs=(dest/'run.log').read_text().splitlines()
    arms=[]
    for i,line in enumerate(runs):
        name,_,_,_,peak,_=line.split()
        temperatures=json.loads((Path(folder)/f'{i}-sensors.json').read_text())
        log=(Path(folder)/f'{i}-{name}.log').read_text(errors='replace')
        settings=next(s for s in log.splitlines() if s.startswith('[server] ') and 'ctx=32768' in s)
        if not all(x in settings.split() for x in ['drafter=dflash2','reserve=2304MiB','spec=8']):
            raise ValueError(f'Unexpected configuration: {settings}')
        arm=dict(name=name,peak_mib=int(peak),hot_c=max(max(s[2:]) for s in temperatures))
        if path.name.startswith('ple115-'):
            mode='ram' if name=='ram' else 'direct'
            if 'ple-io='+mode not in settings.split(): raise ValueError(settings)
            ram=bool(re.search(r'(?:placed\s+n-gram table\s+|loaded.*n-gram table=)\d+\.\d+GiB',log))
            if ram!=(mode=='ram'):raise ValueError(f'Unexpected RAM placement: {path}')
            arm.update(ple=mode,ram_placement=ram)
            if record['key']=='STQ_ROWS':
                if 'ple-row-cache='+name not in settings.split():raise ValueError(settings)
                arm['configured_rows']=int(name)
            if record['key']=='RF_PLE_DRIVE':
                trace=next(s for s in log.splitlines() if s.startswith('profile-B: engine='))
                model=trace.split(' model=')[1].split(' PLE=')[0]
                if model.startswith('/run/media/arun/strata-offload/')!=(name=='dedicated'):
                    raise ValueError(trace)
                arm['model']=model
            arm['drive_reads']=next((s.split(': ',1)[1] for s in log.splitlines() if s.startswith('Board-wide NVMe read MiB')),None)
        arms.append(arm)
    record['arms']=arms
    return record


def save():
    groups=['draft115-tile4','draft115-tile4-groups32','draft115-tile4-groups48',
            'cache115-interval','cache115-decay','cache115-swaps','ple115-ram','ple115-rows','ple115-drive']
    result={}
    for name in groups:
        paths=[ROOT/(name+('-pair' if name.startswith('draft') else '')+'.log')]
        reverse=ROOT/(name+'-reverse.log')
        if name.startswith('ple') or reverse.exists():paths.append(reverse)
        records=[evidence(p) for p in paths]
        retained=[set(r['keep']+(['pooled'] if r['keep_pooled'] else [])) for r in records]
        repeated=sorted(set.intersection(*retained)) if len(records)==2 and not any(r['different_answers'] for r in records) else []
        result[name]=dict(pairs=records,retained=sorted(set.union(*retained)),confirmed=repeated)
        print(name, [r['pooled']['gain_pct'] for r in records],result[name]['retained'],repeated)
    target=ROOT/'profile115.json'
    tmp=target.with_suffix('.tmp');tmp.write_text(json.dumps(result,indent=2)+'\n');tmp.replace(target)


if __name__=='__main__':save()
