"""Render only opt-in credits for maintainer-reviewed fixed reference reports."""
import re
from community_review import registry, require
from gpu_inventory import FAMILY


def render(rows):
    lines=['# Community recognition','','These badges recognize reviewed Qwen3 1.7B HIP reference tests. They do not certify other models or prove independent replication.','',
           '| Contributor | Test badge | Hardware target | Reviewed evidence |','|---|---|---|---|']
    for row in sorted(rows,key=lambda r:r['issue']):
        handle=row['contributor']
        if handle is None:
            continue
        gfx=row['gfx']
        number=row['issue']
        require(re.fullmatch('[a-zA-Z0-9-]{1,39}',handle) and type(number) is int and number>0, 'identity')
        badge,count={'standard':('Reference tester',3),'extended':('Extended tester',10)}[row['tier']]
        require(row['launches']==count and row['model']=='qwen17' and gfx in FAMILY, 'badge')
        lines.append(f'| [{handle}](https://github.com/{handle}) | **{badge}** · {count} launches | **{FAMILY[gfx]}** · `{gfx}` | [#{number}](https://github.com/arunniperk/radeon-foundry/issues/{number}) |')
    if len(lines)==6:
        lines.append('| Awaiting first opt-in contributor | — | — | — |')
    return '\n'.join(lines)+'\n'


if __name__=='__main__':
    print(render(registry()),end='')
