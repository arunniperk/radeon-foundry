"""Profile A: fixed-format Qwen4 checks, no execution of generated code."""
import ast, base64, json, os, signal, sys, time
from pathlib import Path

def cases():
    yield 'trace', 'Python: a=[1,2]; b=[a,a[:]]; a.append(3); b[1][0]=8. Give only the JSON value of b.', '[[1,2,3],[8,2]]'
    yield 'code', 'Write the Python return expression for rotating list xs left by k positions, including empty lists. Use precisely the idiom: if xs is truthy concatenate the slice from k modulo len(xs) with the slice up to that index, otherwise return []. Use a conditional expression. Reply only with the expression, no return keyword.', 'xs[k%len(xs):]+xs[:k%len(xs)] if xs else []'
    yield 'order', 'Four unique runners A,B,C,D finished. D immediately followed B. A came before B. C came after D. Give the order from first to last as four uppercase letters without spaces.', 'ABDC'
    yield 'number', 'Find the smallest positive integer with remainder 2 modulo 5, remainder 3 modulo 7 and remainder 1 modulo 3. Reply only with the number.', '52'
    yield 'ledger', 'The Amber code is AT-5917.\n'+' ordinary'*9700+'\nThe Maple code is MK-8821.\n'+' ordinary'*9700+'\nThe Pine code is PN-1630.\n'+' ordinary'*9700+'\nReturn only the three codes in Pine, Amber, Maple order separated by commas with no spaces.', 'PN-1630,AT-5917,MK-8821'
    img=Path('/usr/share/icons/hicolor/128x128/apps/google-chrome.png').read_bytes()
    yield 'vision', [dict(type='image_url',image_url=dict(url='data:image/png;base64,'+base64.b64encode(img).decode())),dict(type='text',text='Which browser does the icon represent? Reply only with its name.')], 'Chrome'

def score(name, text, expected):
    if name=='code':
        try:
            return ast.dump(ast.parse(text,mode='eval'))==ast.dump(ast.parse(expected,mode='eval'))
        except (SyntaxError,ValueError,RecursionError): return False
    if name=='vision': return text in ('Chrome','Google Chrome')
    return ''.join(text.split())==expected

def main():
    root=Path(__file__).resolve().parents[2]
    os.chdir(root/'build/rf-final-validation');sys.path.insert(0,os.getcwd())
    import tune, benchmark
    control='--control' in sys.argv
    folder=root/('Profiles/B/runs' if control else 'Profiles/A/runs')/f'{time.time_ns()}-quality';folder.mkdir(mode=0o700)
    print(folder,flush=True)
    env=dict(os.environ,STQ_VISION='1',STQ_CTX='32768',STQ_RESERVE='2304',WIDTH='8',RF_CONFIRM='1',RF_DEV_OUTPUT=str(folder),RF_UNIVERSAL='stock',RF_HOT=str(Path.cwd()/'logs/hot-1798023568420009953/expert.bin'),STQ_DECAY='0.85',STQ_EVERY='1')
    def run():
        model=benchmark.request('models')['data'][0]['id']
        if control:
            for name,prompt,limit in [
                ('warm','Reply only with the result of 14 times 8.',512),
                ('adventure','Write a self-contained Python implementation of a text adventure game with at least 12 rooms, an inventory, NPC dialogue, puzzles, and save/load. Include the complete runnable code and unit tests.',1024),
                ('sqlite','Write a complete Python SQLite inventory management application with migrations, transaction handling, a command line interface, CSV export, audit history and unit tests. Include all code and a detailed explanation.',1024)]:
                reply=benchmark.request('chat/completions',dict(model=model,temperature=0,seed=42,max_tokens=limit,messages=[dict(role='user',content=prompt)]),timeout=180)
                (folder/(name+'.json')).write_text(json.dumps(reply))
                print(name,reply['usage']['completion_tokens'],reply.get('timings',{}).get('predicted_per_second'),flush=True)
        for name,prompt,expected in cases():
            reply=benchmark.request('chat/completions',dict(model=model,temperature=0,seed=42,max_tokens=2048 if name!='ledger' else 1024,messages=[dict(role='user',content=prompt)]),timeout=180)
            c=reply['choices'][0]; text=(c['message'].get('content') or '').strip()
            n=reply['usage']['prompt_tokens']
            row=dict(name=name,ok=c['finish_reason']=='stop' and score(name,text,expected) and (name!='ledger' or n>=28000),answer=text,prompt=n,finish=c['finish_reason'])
            (folder/(name+'.json')).write_text(json.dumps(row))
            print(name,row['ok'],n,repr(text[:120]),flush=True)
        raise Done
    class Done(Exception): pass
    tune.compact_documents=run
    def abort(*_):raise TimeoutError('Overall limit')
    signal.signal(signal.SIGALRM,abort);signal.alarm(560)
    board=tune.primary();assert board.name=='0000:0d:00.0'
    tune.wait_for_vram(board,45)
    with (folder/'server.log').open('x') as log:
        try: tune.measure('qwen4',env,'stock',log,True)
        except Done: pass
    if list(folder.glob('*.guard')):raise RuntimeError('board cutoff')
    (folder/'exit-code').write_text('0\n')

if __name__=='__main__':main()
