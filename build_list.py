"""Builds chase_to_hurdles.csv: every horse whose most recent UK or Irish run was a chase, within the last 365 days.
Rule fixed 25 Dec 2026. Runs every night on GitHub Actions. Standard library only, no passwords or keys.
If anything looks wrong it stops with an error and leaves the previous list in place."""
import csv, datetime as D, json, os, re, sys, time, urllib.error, urllib.request
SRC = os.environ.get('SRC', 'https://raw.githubusercontent.com/tastethewhip/tastethewhip.github.io/HEAD/{y}.html')
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'chase_to_hurdles.csv')
MAX_AGE, MAX_GAP, LOW, HIGH = 365, 5, 2300, 4300
TRACKS = set(open(os.path.join(HERE, 'courses.txt'), encoding='utf-8').read().split('\n')) - {''}
FIX = {'EPSOM DOWNS':'EPSOM','CHELMSFORD':'CHELMSFORD CITY','BANGOR':'BANGOR-ON-DEE','GOWRAN':'GOWRAN PARK','STRATFORD-ON-AVON':'STRATFORD','THE CURRAGH':'CURRAGH','NEWMARKET JULY':'NEWMARKET','PERTH HUNT':'PERTH','ROYAL ASCOT':'ASCOT'}
strip = lambda s: re.sub(r'\s*\([A-Z]{2,3}\)\s*$', '', s)
key = lambda s: re.sub(r'[^A-Z0-9]', '', strip(s).upper())
def course(s): s = re.sub(r'\s*\(.*?\)', '', s).upper().strip().replace('.', ''); return FIX.get(s, s)
def fetch(req, timeout=300, tries=4, wait=20):
    """Download, trying again after a pause when the other end is busy or the connection drops."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: return r.read().decode('utf-8', 'replace')
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == tries - 1: raise
        except (urllib.error.URLError, ConnectionError, TimeoutError):
            if n == tries - 1: raise
        print('download failed, trying again'); time.sleep(wait * (n + 1))
def were_run(rows, date, course, off, pos, comment):
    """Drop abandoned races. The source leaves positions blank for an abandoned race, but has also lost the positions of races that were run
    (three whole meetings on 29 November 2026), so a race counts as run if any runner in it has a position or a race comment."""
    ran = {(r[date], r[course], r[off]) for r in rows if r[pos] or len(r[comment] or '') > 5}
    return [r for r in rows if (r[date], r[course], r[off]) in ran]
def load(y):
    try:
        t = fetch(SRC.format(y=y))
    except urllib.error.HTTPError as e:
        if e.code == 404: return []
        raise
    k = t.find('"data":[['); cols = re.findall(r'\{"title":"([^"]*)"\}', t[t.rfind('"columns":', 0, k):k])
    if k < 0 or not {'date','course','type','horse','pos','off','comment'} <= set(cols): raise SystemExit(f'{y}: the results page has changed layout')
    rows, _ = json.JSONDecoder().raw_decode(t, k + 7); rows = were_run(rows, *map(cols.index, ('date','course','off','pos','comment'))); i = [cols.index(c) for c in ('date','course','type','horse')]
    return [tuple(r[j] for j in i) for r in rows]
def main():
    today = D.date.fromisoformat(os.environ['TODAY']) if os.environ.get('TODAY') else D.date.today(); last = {}; seen = {}; newest = ''
    for y in (today.year - 1, today.year):
        for date, crs, typ, horse in load(y):
            if crs not in seen: seen[crs] = course(crs) in TRACKS
            if not seen[crs]: continue
            k = key(horse); newest = max(newest, date)
            if k not in last or date >= last[k][0]: last[k] = (date, typ, horse)
    if not newest: raise SystemExit('no results found')
    end = D.date.fromisoformat(newest[:10])
    names = dict(csv.reader(open(os.path.join(HERE, 'betfair_names.csv'), encoding='utf-8')))
    clean = lambda h: re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z0-9 ]', '', strip(h))).strip()
    out = sorted({names.get(k) or clean(h) for k, (d, t, h) in last.items() if t == 'Chase' and (end - D.date.fromisoformat(d[:10])).days <= MAX_AGE})
    if not LOW < len(out) < HIGH: raise SystemExit(f'{len(out)} horses is outside the normal range')
    if os.path.exists(OUT):
        old = {r[1] for r in list(csv.reader(open(OUT, encoding='utf-8')))[1:]}; moved = len(old ^ set(out))
        if old and moved > .35 * len(old): raise SystemExit(f'{moved} names changed at once, which is not normal')
    else: old = set()
    tmp = OUT + '.tmp'
    with open(tmp, 'w', encoding='utf-8', newline='') as f: f.write('Provider,SelectionName,MarketType,BetType\r\n' + ''.join(f'ChaseToHurdles,{n},WIN,LAY\r\n' for n in out))
    os.replace(tmp, OUT); print(f'results to {end} | {len(out)} horses | {len(set(out)-old)} added, {len(old-set(out))} removed')
    if (today - end).days > MAX_GAP: raise SystemExit(f'results stop at {end}: the source has not been updated. The list was still built; build_cards.py takes off any of today\'s runners that have raced since')
if __name__ == '__main__': main()
