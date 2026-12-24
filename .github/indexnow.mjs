import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync } from 'node:fs';
import { setTimeout as delay } from 'node:timers/promises';

const host = 'arunniperk.github.io';
const base = `https://${host}/radeon-foundry/`;
const key = '8ac92f5905e444a3b8421df5842401c6';
const keyFile = `${key}.txt`;
const before = process.env.BEFORE;
const git = (...args) => execFileSync('git', args, {encoding: 'utf8'});
const changed = before && !/^0+$/.test(before)
  ? git('diff', '--no-renames', '--name-only', '-z', before, 'HEAD').split('\0')
  : [keyFile];
const pages = new Set();
const check = new Set([keyFile]);
const pageURL = file => base + (file === 'index.html' ? '' : file);
const sitemap = readFileSync('sitemap.xml', 'utf8');
for (const file of changed) {
  if (!/^[\w.-]+$/.test(file) || file.startsWith('google')) continue;
  if (file === keyFile || file === 'sitemap.xml' || /\.(css|js|svg|ttf)$/.test(file)) {
    check.add(file);
    for (const [,url] of sitemap.matchAll(/<loc>([^<]+)<\/loc>/g)) {
      if (!url.startsWith(base) || !/^(?:[\w-]+\.html)?$/.test(url.slice(base.length))) continue;
      const page = url.slice(base.length) || 'index.html';
      if (file === keyFile || file === 'sitemap.xml' || readFileSync(page,'utf8').includes(file)) pages.add(page);
    }
  } else if (file.endsWith('.html')) pages.add(file);
}
const urlList = [...pages].map(pageURL);
console.log('IndexNow URLs:', urlList);
if (!pages.size || process.argv.includes('--dry-run')) process.exit(0);

// Pages deploys separately. Wait for matching bytes or a confirmed deletion.
async function live(file) {
  const response = await fetch(`${pageURL(file)}?rev=${process.env.GITHUB_SHA}`, {signal: AbortSignal.timeout(12000)});
  if (!existsSync(file)) return response.status === 404;
  return response.ok && readFileSync(file).equals(Buffer.from(await response.arrayBuffer()));
}
const pending = new Set([...check, ...pages]);
for (let i = 0; pending.size && i < 24; i++) {
  if (i) await delay(12000);
  await Promise.all([...pending].map(async file => {
    if (await live(file).catch(() => false)) pending.delete(file);
  }));
}
if (pending.size) throw Error(`Unconfirmed deployment: ${[...pending]}`);
const result = await fetch('https://api.indexnow.org/indexnow', {
  method: 'POST', headers: {'Content-Type':'application/json; charset=utf-8'},
  body: JSON.stringify({host, key, keyLocation: base + keyFile, urlList}),
  signal: AbortSignal.timeout(30000)
});
console.log(`IndexNow HTTP ${result.status}`);
if (![200,202].includes(result.status)) throw Error(await result.text());
