"""9/11/2026: the editor's view of link health and help status, for the OWNER only.

These files used to be read from the public provider-data branch. The links now live in the private repository
ZZAnime-datos, so the editor gets them from zzanime-respaldo under /owner/, which channel_gate.mjs answers only
for the editor owner (Supabase zz_editor_access with authenticator). Only what the editor shows is kept: dead
links (episode, provider, url, date, excluded) and the summary of the last check. Parts stay under 1.5 MB."""
import json,os,re,urllib.request
from pathlib import Path
from no_redirect import NO_REDIRECT

PART = 1_500_000
KEEP = ('episode', 'family', 'name', 'url', 'checkedAt', 'excluded', 'state')


def raw(value):
    return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True).encode()


def cloud_runs(token, fetch=None):
    """10/11/2026: the latest cloud tasks for the editor's «Nube» card. The editor asked GitHub directly and ran out of
    the 60 anonymous requests per hour shared by the owner's connection; the cloud asks with its own token instead.
    Only name, state and dates are kept. None when GitHub cannot be read."""
    url = 'https://api.github.com/repos/ZZCoreDev/ZZAnime/actions/runs?per_page=60'
    try:
        if fetch:
            data = fetch(url)
        else:
            req = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json', 'User-Agent': 'ZZAnime-Nube/1'})
            with NO_REDIRECT.open(req, timeout=20) as r:
                data = json.loads(r.read())
        keep = ('name', 'status', 'conclusion', 'updated_at', 'workflow_id', 'html_url')
        return {'workflow_runs': [{k: run.get(k) for k in keep} for run in data.get('workflow_runs', [])]}
    except Exception:
        return None


BACKUP_RUNS = 'https://api.github.com/repos/ZZCoreDev/ZZAnime/actions/workflows/supabase-backup.yml/runs?per_page=10'


def backup_runs(token, fetch=None):
    """16/11/2026 (Robin, mejora A): the weekly Supabase copy never showed in the semáforo (the 60 latest runs cover a
    few hours). Asked apart: state of the latest run and date of the latest good one. Only states and dates; None when
    GitHub cannot be read."""
    try:
        if fetch:
            data = fetch(BACKUP_RUNS)
        else:
            req = urllib.request.Request(BACKUP_RUNS, headers={'Authorization': 'Bearer ' + token, 'Accept': 'application/vnd.github+json', 'User-Agent': 'ZZAnime-Nube/1'})
            with NO_REDIRECT.open(req, timeout=20) as r:
                data = json.loads(r.read())
        runs = [r for r in data.get('workflow_runs') or [] if isinstance(r, dict)]
        latest = runs[0] if runs else None
        ok = next((r for r in runs if r.get('status') == 'completed' and r.get('conclusion') == 'success'), None)
        return {'latest': {k: latest.get(k) for k in ('status', 'conclusion', 'updated_at', 'event')} if latest else None,
                'lastOkAt': ok.get('updated_at') if ok else None}
    except Exception:
        return None


def semaforo(folder, health, now, backup=None):
    """14/11/2026 (Robin): traffic light of the editor's Sistema. Servers: per family, the links checked in the 48 hours
    before the last check (alive / dead / unknown). JK copy: the last batch the PC sent and the cloud imported. Only
    counts and dates; no link leaves here."""
    out = {'schema': 1, 'builtAt': now, 'servers': {}, 'jk': None}
    if backup is not None:
        out['backup'] = backup
    last = (health or {}).get('last') or {}
    edge = float(last.get('checkedAt') or 0) - 48 * 3600
    for v in ((health or {}).get('links') or {}).values():
        if float(v.get('checkedAt') or 0) < edge:
            continue
        fam = str(v.get('family') or '?')[:20]
        row = out['servers'].setdefault(fam, {'alive': 0, 'dead': 0, 'unknown': 0})
        state = v.get('state')
        row[state if state in ('alive', 'dead') else 'unknown'] += 1
    out['serversCheckedAt'] = last.get('checkedAt')
    pc = Path(folder) / 'pc-import-status.json'
    if pc.exists():
        try:
            x = json.loads(pc.read_bytes())
            out['jk'] = {k: x.get(k) for k in ('checkedAt', 'state', 'imported', 'series')}
        except ValueError:
            pass
    return out


def popular(folder):
    """14/11/2026 (Robin): «Lo más visto» of the editor's Resumen: series and how many different devices / networks
    watched them (play-stats.json, devices older than 24 h). Only JK series addresses and counts; nothing personal."""
    path = Path(folder) / 'play-stats.json'
    if not path.exists():
        return None
    try:
        x = json.loads(path.read_bytes())
    except ValueError:
        return None
    rows = []
    for r in x.get('popular') or []:
        s = r.get('series')
        if isinstance(s, str) and s.startswith('https://jkanime.net/') and len(s) < 200:
            rows.append({'series': s, 'devices': int(r.get('devices') or 0), 'networks': int(r.get('independentNetworks') or 0)})
    return {'schema': 1, 'checkedAt': x.get('checkedAt'), 'minDeviceAgeHours': x.get('minDeviceAgeHours'), 'popular': rows[:50]}


# 17/11 (Robin): «Avisos de la gente» in the editor. People's «no funciona» reports (2+ devices, from help_chain) for the
# owner to judge by hand: nothing is withdrawn automatically. The reports come from the public, so every field is
# rechecked here (JK chapter address, short server name, plain https link without user, port, quotes or spaces).
EPISODE = re.compile(r'https://jkanime\.net/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,120}/[1-9][0-9]{0,4}/')
LINK = re.compile(r'''https://[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*\.[a-z]{2,24}/[^\s"'<>\@]{0,450}''', re.I)
NAME = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._+-]{0,39}')


def reports(folder):
    path = Path(folder) / 'dead-reports.json'
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_bytes())
    except ValueError:
        return None
    out, seen = [], set()
    for x in (data.get('links') or [])[:300]:
        if not isinstance(x, dict):
            continue
        episode, url, name, family = x.get('episode'), x.get('url'), x.get('name'), x.get('family')
        devices, asns, first = x.get('devices'), x.get('asns'), x.get('first')
        if not (isinstance(episode, str) and EPISODE.fullmatch(episode) and isinstance(url, str) and LINK.fullmatch(url)
                and isinstance(name, str) and NAME.fullmatch(name) and isinstance(family, str) and NAME.fullmatch(family)
                and type(devices) is int and 2 <= devices <= 100000 and type(asns) is int and 0 <= asns <= 100000
                and type(first) in (int, float) and 0 < first < 4102444800000) or (episode, url) in seen:
            continue
        seen.add((episode, url))
        out.append({'episode': episode, 'url': url, 'name': name, 'family': family.lower(), 'devices': devices, 'asns': asns, 'first': int(first)})
    return {'schema': 1, 'checkedAt': data.get('checkedAt') if isinstance(data.get('checkedAt'), str) else None, 'links': out}


# 17/11 (Robin): «Copia de JK» in the editor's Sistema: summary of the PC copy's last round (work/jk-copia/vuelta.cjs),
# pushed by the PC to the private branch pc-summary and copied here by provider-hourly. Every field is checked again.
JK_SERIES = re.compile(r'https://jkanime\.net/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,120}/')
JK_REASONS = ('noProviders', 'redirect', 'oddList', 'network', 'other')
STAMP = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d{1,6})?Z')


def jk_copy(folder):
    path = Path(folder) / 'jk-copy-summary.json'
    if not path.exists() or path.stat().st_size > 200000:
        return None
    try:
        x = json.loads(path.read_bytes())
    except ValueError:
        return None
    if not isinstance(x, dict) or x.get('schema') != 1:
        return None
    count = lambda v: v if type(v) is int and 0 <= v <= 10_000_000 else 0
    stamp = lambda v: v if isinstance(v, str) and STAMP.fullmatch(v) else None
    r = x.get('round') if isinstance(x.get('round'), dict) else {}
    reasons = x.get('reasons') if isinstance(x.get('reasons'), dict) else {}
    out = {'schema': 1, 'builtAt': stamp(x.get('builtAt')),
           'round': {'startedAt': stamp(r.get('startedAt')), 'updatedAt': stamp(r.get('updatedAt')), 'finished': r.get('finished') is True,
                     'done': count(r.get('done')), 'total': count(r.get('total')), 'refreshedEpisodes': count(r.get('refreshedEpisodes'))},
           'reasons': {k: count(reasons.get(k)) for k in JK_REASONS}, 'worst': []}
    red = x.get('redirect')
    if isinstance(red, dict):
        out['redirect'] = {'recovered': count(red.get('recovered')), 'held': count(red.get('held'))}
    for w in (x.get('worst') or [])[:20] if isinstance(x.get('worst'), list) else []:
        if not isinstance(w, dict) or not isinstance(w.get('url'), str) or not JK_SERIES.fullmatch(w['url']) or w.get('reason') not in JK_REASONS:
            continue
        title = w.get('title') if isinstance(w.get('title'), str) else ''
        title = '' if len(title) > 180 or re.search(r'[\x00-\x1f\x7f]', title) else title
        out['worst'].append({'url': w['url'], 'title': title, 'count': count(w.get('count')), 'reason': w['reason']})
    # 17/11 (Robin): the two Spanish copies (animeav1 latino, monoschinos latino/castellano).
    text = lambda v, n: v if isinstance(v, str) and len(v) <= n and not re.search(r'[\x00-\x1f\x7f]', v) else ''
    slug = lambda v: v if isinstance(v, str) and re.fullmatch(r'[a-z0-9][a-z0-9-]{0,129}', v) else ''
    spanish = x.get('spanish') if isinstance(x.get('spanish'), dict) else {}
    out['spanish'] = {}
    for name in ('animeav1', 'monoschinos'):
        s = spanish.get(name)
        if not isinstance(s, dict):
            continue
        row = {'fullDoneAt': stamp(s.get('fullDoneAt')), 'lastRunAt': stamp(s.get('lastRunAt'))}
        row.update({k: count(s.get(k)) for k in ('series', 'castellano', 'latino', 'chapters', 'withLinks')})
        row['failed'] = [{'slug': slug(f.get('slug')), 'reason': text(f.get('reason'), 120), 'at': stamp(f.get('at'))}
                         for f in (s.get('failed') if isinstance(s.get('failed'), list) else [])[:20] if isinstance(f, dict) and slug(f.get('slug'))]
        row['apart'] = []
        for a in (s.get('apart') if isinstance(s.get('apart'), list) else [])[:50]:
            if not isinstance(a, dict) or not slug(a.get('slug')):
                continue
            item = {'slug': a['slug'], 'title': text(a.get('title'), 180), 'jkTitle': text(a.get('jkTitle'), 180)}
            if isinstance(a.get('jk'), str) and JK_SERIES.fullmatch(a['jk']):
                item['jk'] = a['jk']
            row['apart'].append(item)
        out['spanish'][name] = row
    return out


KINDS = ('Serie', 'ONA', 'OVA', 'Película', 'Especial')
COVER = re.compile(r'[a-f0-9]{64}\.(?:jpg|png|webp)')


def jk_fichas(folder):
    """11/12/2026 (Robin): what «Mis fichas» needs besides its fixed list: the new JK series (read by the PC), the chapters that
    exist and have no links (archive-coverage.json) and when the PC copied JK for the last time. No links here."""
    folder = Path(folder)
    text = lambda v, n: re.sub(r'[\x00-\x1f\x7f]', ' ', v)[:n].strip() if isinstance(v, str) else ''
    out = {'schema': 1, 'copiedAt': None, 'series': [], 'gaps': {}}
    try:
        x = json.loads((folder / 'jk-copy-summary.json').read_bytes())
    except (OSError, ValueError):
        x = {}
    if isinstance(x, dict):
        at = (x.get('round') or {}).get('updatedAt') if isinstance(x.get('round'), dict) else None
        out['copiedAt'] = at if isinstance(at, str) and STAMP.fullmatch(at) else None
        for r in (x.get('newSeries') if isinstance(x.get('newSeries'), list) else [])[:100]:
            if not isinstance(r, dict) or not isinstance(r.get('url'), str) or not JK_SERIES.fullmatch(r['url']) or not text(r.get('title'), 180):
                continue
            year = r.get('year') if type(r.get('year')) is int and 1950 <= r['year'] <= 2050 else 0
            cover = r.get('cover') if isinstance(r.get('cover'), str) and COVER.fullmatch(r['cover']) else ''
            out['series'].append([text(r['title'], 180), r['url'], 'https://zzanime-portadas.zzcoredev.workers.dev/posters/' + cover if cover else '', year, text(r.get('synopsis'), 1200), r.get('type') if r.get('type') in KINDS else ''])
    try:
        rows = json.loads((folder / 'archive-coverage.json').read_bytes())['series']
        for row in rows:
            numbers = sorted({int(u.rstrip('/').rsplit('/', 1)[1]) for u in row.get('missing', [])})
            if numbers and JK_SERIES.fullmatch(row['series']):
                out['gaps'][row['series']] = numbers[:500]
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError):
        out['gaps'] = {}
    return out


def build(folder, token=None, fetch=None):
    """{published name: bytes} for the owner; empty when the state files are absent."""
    folder = Path(folder)
    out = {}
    token = token if token is not None else os.environ.get('GH_TOKEN', '')
    runs = cloud_runs(token, fetch) if token else None
    if runs is not None:
        out['owner/cloud-runs.json'] = raw(runs)
    import time
    health_file = folder / 'link-health.json'
    backup = backup_runs(token, fetch) if token else None
    out['owner/semaforo.json'] = raw(semaforo(folder, json.loads(health_file.read_bytes()) if health_file.exists() else None, time.time(), backup))
    seen = popular(folder)
    if seen is not None:
        out['owner/popular.json'] = raw(seen)
    help_status = folder / 'help-status.json'
    if help_status.exists():
        out['owner/help-status.json'] = raw(json.loads(help_status.read_bytes()))
    if (folder / 'jk-copy-summary.json').exists():
        out['owner/fichas-jk.json'] = raw(jk_fichas(folder))
    copy = jk_copy(folder)
    if copy is not None:
        out['owner/jk-copy.json'] = raw(copy)
    said = reports(folder)
    if said is not None:
        out['owner/dead-reports.json'] = raw(said)
    health_path = folder / 'link-health.json'
    if not health_path.exists():
        return out
    health = json.loads(health_path.read_bytes())
    dead = {key: {k: v[k] for k in KEEP if k in v} for key, v in sorted((health.get('links') or {}).items()) if v.get('state') == 'dead'}
    parts, current, size = [], {}, 0
    for key, value in dead.items():
        cost = len(raw({key: value}))
        if current and size + cost > PART:
            parts.append(current)
            current, size = {}, 0
        current[key] = value
        size += cost
    if current or not parts:
        parts.append(current)
    if len(parts) > 40:
        raise ValueError('Owner link health too large')
    for number, links in enumerate(parts):
        out[f'owner/link-health-{number}.json'] = raw({'schema': 1, 'part': number, 'links': links})
    out['owner/link-health.json'] = raw({'schema': 1, 'parts': len(parts), 'last': health.get('last') or {}})
    return out
