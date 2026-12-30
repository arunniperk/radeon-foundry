set -eu
node_modules/.bin/esbuild app.jsx --loader:.md=text --define:__DESKTOP__=false --bundle --minify --outfile=out.js --legal-comments=inline
node_modules/.bin/esbuild app.jsx --loader:.md=text --define:__DESKTOP__=true --bundle --minify --outfile=dist/app.js --legal-comments=inline
node_modules/.bin/tailwindcss -i style.css --content './*.jsx' -o out.css --minify
python3 - <<'PY'
from pathlib import Path as P
import base64
html='<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Radeon Foundry · Design Lab</title><style>'
for n,name in [('inter','Inter'),('jetbrains-mono','JetBrains Mono')]:
 d=P('node_modules/@fontsource-variable')/n
 html+="@font-face{font-family:'"+name+"';font-weight:100 900;src:url(data:font/woff2;base64,"+base64.b64encode((d/'files'/f'{n}-latin-wght-normal.woff2').read_bytes()).decode()+")}/*"+(d/'LICENSE').read_text()+"*/"
html+=P('out.css').read_text()+'</style><body><div id="root"></div><script>'+P('out.js').read_text().replace('</script','<\\/script')+'</script></body></html>'
P('index.html').write_text(html)
desktop=P('dist')
desktop.mkdir(exist_ok=True)
policy="default-src 'none'; script-src 'self'; style-src 'unsafe-inline'; font-src data:; img-src data:; base-uri 'none'; form-action 'none'"
page=html.split('<script>')[0].replace('<title>',f'<meta http-equiv="Content-Security-Policy" content="{policy}"><title>')
(desktop/'index.html').write_text(page+'<script src="app.js"></script></body></html>')
PY
