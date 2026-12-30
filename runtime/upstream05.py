"""Public upstream metadata checks. A changed pin does not imply compatible files."""
import hashlib
from http.client import HTTPSConnection, HTTPException
import json
from pathlib import Path
import re
import tempfile
import threading
import time


SOURCE = Path(__file__).resolve().parent
DAY = 86400
REPO = r'([\w-][\w.-]*/[\w-][\w.-]*)'
SHA = r'[0-9a-fA-F]{40}'
MODEL = re.compile(r'https://huggingface\.co/' + REPO + rf'/resolve/({SHA})/\S+', re.ASCII)
COMMIT = re.compile(r'https://codeload\.github\.com/' + REPO + rf'/tar\.gz/({SHA})', re.ASCII)
RELEASE = re.compile(r'https://github\.com/' + REPO + r'/releases/download/([\w.-]+)/\S+', re.ASCII)
APP = 'arunniperk/radeon-foundry'


def _metadata(kind, repo):
    # Direct TLS connections: no redirects, environment proxies or credential helpers.
    if kind == 'model':
        host, path = 'huggingface.co', f'/api/models/{repo}?expand=sha'
    else:
        endpoint = 'commits?per_page=1' if kind == 'commit' else 'releases/latest'
        host, path = 'api.github.com', f'/repos/{repo}/{endpoint}'
    conn = HTTPSConnection(host, timeout=5)
    try:
        conn.request('GET', path, headers={'User-Agent': 'Radeon-Foundry', 'Accept': 'application/json'})
        response = conn.getresponse()
        if response.status != 200:
            return None
        data = json.loads(response.read(512 * 1024))
        if kind == 'commit':
            data = data[0]
        if not isinstance(data, dict):
            return None
        if kind == 'release':
            tag = data.get('tag_name')
            return tag if isinstance(tag, str) and tag else None
        sha = data.get('sha')
        return sha.lower() if isinstance(sha, str) and re.fullmatch(SHA, sha) else None
    except (OSError, HTTPException, ValueError, KeyError, IndexError, TypeError, RecursionError):
        return None
    finally:
        conn.close()


def _version(value):
    if value and re.fullmatch(r'v?[0-9]{1,8}(?:\.[0-9]{1,8}){1,2}', value):
        parts = tuple(map(int, value.lstrip('v').split('.')))
        return parts + (0,) * (3 - len(parts))


def _read(name):
    try:
        return (SOURCE / name).read_text().strip()
    except (OSError, UnicodeError):
        return ''


def _pins(catalog):
    models = {}
    for key, entry in catalog.items():
        pins = set()
        for item in entry.get('files', []):
            match = MODEL.fullmatch(str(item.get('url', '')))
            pins.add((match[1], match[2].lower()) if match else ('', ''))
        models[key] = sorted(pins or {('', '')})
    engines = set()
    for row in _read('engines.tsv').splitlines():
        url = row.split('\t')[-1]
        if match := COMMIT.fullmatch(url):
            engines.add(('commit', match[1], match[2].lower()))
        elif match := RELEASE.fullmatch(url):
            engines.add(('release', *match.groups()))
    return models, sorted(engines)


class Updates:
    def __init__(self, state: Path, catalog: dict):
        self._path = state / 'upstream05.json'
        self._lock = threading.Lock()
        self._timer = None
        self._checking = False
        self._models, self._engines = _pins(catalog)
        self._local = _version(_read('../VERSION'))
        inventory = json.dumps([self._models, self._engines, self._local], sort_keys=True)
        self._key = hashlib.sha256(inventory.encode()).hexdigest()
        self._results = dict.fromkeys(catalog, 'unknown')
        self._summary = dict(checked_at=0, changed_engines=0, unavailable=0, app='Unknown')
        self._load()

    def _load(self):
        try:
            key, summary, results = json.loads(self._path.read_text())
            if (key == self._key and isinstance(results, dict) and results.keys() == self._models.keys()
                    and all(v in ('current', 'changed', 'unknown') for v in results.values())
                    and isinstance(summary, dict) and summary.keys() == self._summary.keys()
                    and all(type(summary[k]) is int and summary[k] >= 0
                            for k in ('checked_at', 'changed_engines', 'unavailable'))
                    and 0 < summary['checked_at'] <= time.time()
                    and re.fullmatch(r'Unknown|Current|Ahead of release|v[0-9.]+ available', summary['app'])):
                self._summary, self._results = summary, results
        except (OSError, TypeError, ValueError, RecursionError):
            pass

    def _save(self, summary, results):
        tmp = None
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile('w', dir=self._path.parent, delete=False) as f:
                tmp = Path(f.name)
                json.dump([self._key, summary, results], f)
            tmp.replace(self._path)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def _schedule(self, delay):
        self._timer = threading.Timer(delay, self.start)
        self._timer.daemon = True
        self._timer.start()

    def start(self, force=False):
        """Arm daily refresh; force bypasses freshness but never overlaps a check."""
        with self._lock:
            if self._checking:
                return
            checked = self._summary['checked_at']
            age = time.time() - checked
            if not force and checked and 0 <= age < DAY:
                if not self._timer or self._timer is threading.current_thread():
                    self._schedule(DAY - age)
                return
            if self._timer:
                self._timer.cancel()
            self._checking = True
            threading.Thread(target=self._run, daemon=True).start()

    def snapshot(self):
        with self._lock:
            summary = dict(self._summary, checking=self._checking)
            if self._checking:
                summary['app'] = 'Checking'
                return summary, dict.fromkeys(self._models, 'checking')
            return summary, self._results.copy()

    def _run(self):
        try:
            summary, results = self._check()
            try:
                self._save(summary, results)
            except OSError:
                pass  # A read-only state directory still permits in-memory results.
            with self._lock:
                self._summary, self._results = summary, results
        finally:
            with self._lock:
                self._checking = False
                self._schedule(DAY)

    def _check(self):
        heads = {}

        def compare(kind, repo, pin):
            key = kind, repo
            if key not in heads:
                heads[key] = _metadata(kind, repo) if repo else None
            if heads[key] is None:
                return 'unknown'
            return 'current' if heads[key] == pin else 'changed'

        results = {}
        for key, pins in self._models.items():
            states = {compare('model', *pin) for pin in pins}
            results[key] = next(s for s in ('changed', 'unknown', 'current') if s in states)
        changed = sum(compare(*pin) == 'changed' for pin in self._engines)
        tag = _metadata('release', APP)
        latest = _version(tag)
        app = 'Unknown'
        if latest and self._local:
            if latest > self._local:
                app = f"v{tag.lstrip('v')} available"
            else:
                app = 'Current' if latest == self._local else 'Ahead of release'
        unavailable = sum(v is None for v in heads.values()) + (app == 'Unknown')
        return dict(checked_at=int(time.time()), changed_engines=changed,
                    unavailable=unavailable, app=app), results
