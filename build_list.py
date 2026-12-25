"""Builds chase_to_hurdles.csv: every horse whose most recent UK or Irish run was a chase, within the last 365 days.
Rule fixed 25 Dec 2026. Runs every night on GitHub Actions. Standard library only, no passwords or keys.
If anything looks wrong it stops with an error and leaves the previous list in place."""
import csv, datetime as D, json, os, re, sys, urllib.error, urllib.request
SRC = os.environ.get('SRC', 'https://raw.githubusercontent.com/tastethewhip/tastethewhip.github.io/HEAD/{y}.html')
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, 'chase_to_hurdles.csv')
MAX_AGE, MAX_GAP, LOW, HIGH = 365, 5, 2300, 4300
TRACKS = set(open(os.path.join(HERE, 'courses.txt'), encoding='utf-8').read().split('\n')) - {''}
FIX = {'EPSOM DOWNS':'EPSOM','CHELMSFORD':'CHELMSFORD CITY','BANGOR':'BANGOR-ON-DEE','GOWRAN':'GOWRAN PARK','STRATFORD-ON-AVON':'STRATFORD','THE CURRAGH':'CURRAGH','NEWMARKET JULY':'NEWMARKET','PERTH HUNT':'PERTH','ROYAL ASCOT':'ASCOT'}
strip = lambda s: re.sub(r'\s*\([A-Z]{2,3}\)\s*$', '', s)
key = lambda s: re.sub(r'[^A-Z0-9]', '', strip(s).upper())
def course(s): s = re.sub(r'\s*\(.*?\)', '', s).upper().strip().replace('.', ''); return FIX.get(s, s)
def load(y):
    try:
        with urllib.request.urlopen(SRC.format(y=y), timeout=300) as r: t = r.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as e:
        if e.code == 404: return []
        raise
    k = t.find('"data":[['); cols = re.findall(r'\{"title":"([^"]*)"\}', t[t.rfind('"columns":', 0, k):k])
    if k < 0 or not {'date','course','type','horse','pos'} <= set(cols): raise SystemExit(f'{y}: the results page has changed layout')
    rows, _ = json.JSONDecoder().raw_decode(t, k + 7); i = [cols.index(c) for c in ('date','course','type','horse','pos')]
    return [tuple(r[j] for j in i) for r in rows]
def main():
    today = D.date.today(); last = {}; seen = {}; newest = ''
    for y in (today.year - 1, today.year):
        for date, crs, typ, horse, pos in load(y):
            if not pos: continue
            if crs not in seen: seen[crs] = course(crs) in TRACKS
            if not seen[crs]: continue
            k = key(horse); newest = max(newest, date)
            if k not in last or date >= last[k][0]: last[k] = (date, typ, horse)
    if not newest: raise SystemExit('no results found')
    end = D.date.fromisoformat(newest[:10])
    if (today - end).days > MAX_GAP: raise SystemExit(f'results stop at {end}: the source has not been updated')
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
if __name__ == '__main__': main()
