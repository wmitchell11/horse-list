"""Builds quiet_runs.csv: horses with 3 to 9 runs so far whose last run's comment says they were never in the race.
Rule fixed 27 Dec 2026. Uses the same results page as build_list.py. Standard library only, no passwords or keys.
If anything looks wrong it stops with an error and leaves the previous list in place."""
import csv, datetime as D, json, os, re, urllib.error, urllib.request
import build_list as B
HERE = B.HERE; OUT = os.path.join(os.environ.get('OUTDIR', HERE), 'quiet_runs.csv'); TODAY = D.date.fromisoformat(os.environ['TODAY']) if os.environ.get('TODAY') else D.date.today()
FIRST, MAX_AGE, LOW, HIGH = 2026, 400, 400, 2500   # runs_before.csv counts every run before FIRST
QUIET = re.compile(r'never nearer|nearest finish|never on terms|never dangerous|always behind|always towards rear')
dam_key = lambda s: re.sub(r'GB$', '', B.key(s))   # the source has written the same mother as 'X GB' and 'X (GB)'
def load(y):
    try:
        t = B.fetch(B.SRC.format(y=y))
    except urllib.error.HTTPError as e:
        if e.code == 404: return []
        raise
    k = t.find('"data":[['); cols = re.findall(r'\{"title":"([^"]*)"\}', t[t.rfind('"columns":', 0, k):k]); need = ('date', 'off', 'course', 'horse', 'dam', 'pos', 'comment')
    if k < 0 or not set(need) <= set(cols): raise SystemExit(f'{y}: the results page has changed layout')
    rows, _ = json.JSONDecoder().raw_decode(t, k + 7); rows = B.were_run(rows, *map(cols.index, ('date', 'course', 'off', 'pos', 'comment'))); i = [cols.index(c) for c in need]; return [tuple(r[j] for j in i) for r in rows]
def pick(rows, before, today):
    runs = {}; seen = {}; names = {}; newest = ''
    for date, off, crs, horse, dam, pos, com in rows:
        if date >= today.isoformat(): continue
        if crs not in seen: seen[crs] = B.course(crs) in B.TRACKS
        if not seen[crs]: continue
        k = (B.key(horse), dam_key(dam)); newest = max(newest, date); runs.setdefault(k, {})[date, off] = com; names[k] = horse
    out = []; same = {}
    for k, r in runs.items():
        last = max(r)
        if (today - D.date.fromisoformat(last[0][:10])).days > MAX_AGE: continue
        same[k[0]] = same.get(k[0], 0) + 1; n = before.get(k, 0) + sum(d >= f'{FIRST}-01-01' for d, _ in r)
        if 3 <= n <= 9 and QUIET.search((r[last] or '').lower()): out.append(k)
    return newest, [names[k] for k in out if same[k[0]] == 1]   # two active horses with one name cannot be told apart
def main():
    before = {(a, b): int(n) for a, b, n in csv.reader(open(os.path.join(HERE, 'runs_before.csv'), encoding='utf-8'))}
    # horses last seen in 2025 are only needed until February 2027, and their runs are already counted in runs_before.csv
    newest, horses = pick([r for y in range(FIRST - 1 if TODAY.year <= FIRST + 1 else FIRST, TODAY.year + 1) for r in load(y)], before, TODAY)
    if not newest: raise SystemExit('no results found')
    betfair = dict(csv.reader(open(os.path.join(HERE, 'betfair_names.csv'), encoding='utf-8'))); clean = lambda h: re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z0-9 ]', '', B.strip(h))).strip()
    new = sorted({betfair.get(B.key(h)) or clean(h) for h in horses})
    if not LOW < len(new) < HIGH: raise SystemExit(f'{len(new)} horses is outside the normal range')
    if os.path.exists(OUT):
        old = {r[1] for r in list(csv.reader(open(OUT, encoding='utf-8')))[1:]}
        if old and len(old ^ set(new)) > .5 * len(old): raise SystemExit(f'{len(old ^ set(new))} names changed at once, which is not normal')
    with open(OUT + '.tmp', 'w', encoding='utf-8', newline='') as f: f.write('Provider,SelectionName,MarketType,BetType\r\n' + ''.join(f'QuietRuns,{h},WIN,BACK\r\n' for h in new))
    os.replace(OUT + '.tmp', OUT); print(f'quiet runs: results to {newest[:10]}, {len(new)} horses')
    if (TODAY - D.date.fromisoformat(newest[:10])).days > B.MAX_GAP: raise SystemExit(f'results stop at {newest[:10]}: the source has not been updated. The list was still built')
if __name__ == '__main__': main()
