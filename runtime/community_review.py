"""Read a reference issue event locally. Never execute or echo submitted content."""
import argparse
import hashlib
import json
from pathlib import Path
import re
from validate_report import review, unique, require

ROOT = Path(__file__).resolve().parent
CONSENT = 'I reviewed the report and consent to public display of these measurements.'
PRIVACY = 'I excluded raw logs, personal information and private paths.'
CREDIT = 'Show my GitHub handle beside my contribution.'


def inspect_issue(issue, approved):
    body = issue['body'].replace('\r\n', '\n')
    require(len(body) <= 65536 and issue['title'].startswith('[Reference]'), 'issue')
    blocks = re.findall(r'^```json[ \t]*\n(.*?)\n```[ \t]*$', body, re.S | re.M)
    require(len(blocks) == 1 and body.count('```') == 2, 'one JSON block')
    text = body.replace(blocks[0], '')
    def checked(label):
        return any(line in ('- [x] '+label, '- [X] '+label) for line in text.splitlines())
    require(checked(CONSENT) and checked(PRIVACY), 'consent')
    data = json.loads(blocks[0], object_pairs_hook=unique)
    summary = review(data, set(approved))
    signature = summary.split()[-1]
    digest = hashlib.sha256(body.encode()).hexdigest()
    require(data['tier'] in ('standard','extended') and data['protocol']=='rf-reference-512-v1'
            and all(r['exact_answer'] for r in data['runs']), 'standard or extended passing report')
    credit = checked(CREDIT)
    if credit:
        require(re.fullmatch('[a-zA-Z0-9-]{1,39}', issue['user']['login']), 'handle')
    number = issue['number']
    require(type(number) is int and number > 0, 'issue number')
    return dict(issue=number, signature=signature, body_sha256=digest,
                contributor=issue['user']['login'] if credit else None,
                gfx=data['hardware']['gfx'], tier=data['tier'], model=data['model'],
                median=data['median_decode_tps'], launches=len(data['runs']))


def registry():
    entries=json.loads((ROOT/'reviewed.json').read_text(),object_pairs_hook=unique)
    require(len({r['signature'] for r in entries})==len(entries)==len({r['issue'] for r in entries}), 'ledger')
    return entries


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('event',type=Path)
    ap.add_argument('--approve-body',metavar='SHA256',help='after manual review, print a candidate ledger row only')
    args=ap.parse_args()
    try:
        entries=registry()
        issue=json.loads(args.event.read_text(),object_pairs_hook=unique)['issue']
        result=inspect_issue(issue,{r['signature'] for r in entries if r['issue']!=issue['number']})
        old=next((r for r in entries if r['issue']==result['issue']),None)
        if args.approve_body:
            require(args.approve_body==result['body_sha256'], 'changed issue')
            print(json.dumps(result,sort_keys=True))
        else:
            print('### Reference report #'+str(result['issue']))
            print('Checks passed. Human verification required before listing.')
            if old and old!=result:
                print('Previously listed issue changed. Suspend the old entry pending review.')
            print('Body SHA-256:',result['body_sha256'])
            print('Measurements:',result['signature'])
            print('Public attribution requested:',bool(result['contributor']))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,ArithmeticError,RecursionError,IndexError):
        ap.exit(1,'Review blocked. Check consent, one standard/extended JSON block, measurements, duplicates and issue revision. See BOARD_REVIEW.md.\n')


if __name__=='__main__':
    main()
