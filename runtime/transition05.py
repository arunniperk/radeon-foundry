"""Adjust only draft transition scores. The target still verifies every token."""
import re

STRENGTHS=('50','75','100','125','150')


def transform(source,pct):
    anchor='            ext.dflash2_selector_walk(\n'
    if pct not in STRENGTHS or source.count(anchor)!=1 or 'RF_TRANSITION05' in source:
        raise ValueError('Unsupported transition score calibration')
    code=f'''            if not getattr(self, '_rf_transition', False):
                self._rf_transition=True
                print('RF_TRANSITION05 {pct}', flush=True)
'''
    if pct!='100':code+=f'            gate = gate * {int(pct)/100}\n'
    return source.replace(anchor,code+anchor)


def counters(text,pct,replies):
    if pct not in STRENGTHS or 'RF_TRANSITION05 '+pct not in text.splitlines():
        raise ValueError('Draft transition kernel configuration missing')
    calls=[(int(a),int(b)) for a,b in re.findall(r'draft\s+(\d+)/(\d+)',text) if int(b)>1000]
    if len(calls)!=replies+1 or any(a>b or b%15 for a,b in calls):
        raise ValueError('Incomplete draft counters')
    accepted=sum(a for a,b in calls[1:])
    offered=sum(b for a,b in calls[1:])
    return dict(accepted=accepted,offered=offered,rounds=offered//15,accept_pct=100*accepted/offered)
