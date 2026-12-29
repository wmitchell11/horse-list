"""Builds new_yard.csv, course_regulars.csv, first_timers.csv, dark_horses.csv, debut_lays.csv and second_run_lays.csv from today's racecards (theracingapi.com, free plan) and the results history.
Rules fixed 27 Dec 2026. New Yard: first run for a new trainer, last run within 100 days. Course Regulars: handicap, held up in
60%+ of its last five commented runs, two or more earlier wins at today's course (flat and jumps counted apart).
First-Timers: no earlier run in Britain or Ireland, not a handicap. Dark Horses: the First-Timers, plus any horse having its first run for a
new trainer, however long since its last run. Debut Lays: the same horses as First-Timers, for the win market. Second Run Lays: exactly one
earlier run in Britain or Ireland, not a handicap.
The login comes from two GitHub secrets and is never printed. Only horse names and counts are published, never racecard data.
If anything looks wrong it stops with an error. Lists already built for the day stay; older ones are emptied, so an old name is never bet."""
import base64, collections, csv, datetime as D, json, os, re, urllib.error, urllib.request
import build_list as B
HERE = B.HERE; OUTDIR = os.environ.get('OUTDIR', HERE); FIRST = 2026   # cards_before.csv holds everything earlier
DAY = os.environ.get('DAY') or 'today'; STAMP = os.path.join(OUTDIR, 'cards_date.txt')
API = os.environ.get('CARDS') or f'https://api.theracingapi.com/v1/racecards/free?day={DAY}&region_codes=gb&region_codes=ire&limit=500'
HELD = re.compile(r'held up|in rear|towards rear|behind'); HCAP = re.compile(r'andicap|ursery')
NEED = ('date', 'off', 'course', 'type', 'horse', 'dam', 'pos', 'comment', 'trainer')
TITLE = {'MR','MRS','MISS','MS','DR','SIR','LADY','CAPT','CAPTAIN','MAJOR','LORD'}; TAIL = {'BT','BART','JNR','JR','JUNIOR','SNR','SENIOR','II','III'}
dam_key = lambda s: re.sub(r'GB$', '', B.key(s))
code = lambda typ: 'F' if typ == 'Flat' else 'J'
day = lambda s: D.date.fromisoformat(s[:10])
def load(y):
    try:
        t = B.fetch(B.SRC.format(y=y))
    except urllib.error.HTTPError as e:
        if e.code == 404: return []
        raise
    k = t.find('"data":[['); cols = re.findall(r'\{"title":"([^"]*)"\}', t[t.rfind('"columns":', 0, k):k])
    if k < 0 or not set(NEED) <= set(cols): raise SystemExit(f'{y}: the results page has changed layout')
    rows, _ = json.JSONDecoder().raw_decode(t, k + 7); rows = B.were_run(rows, *map(cols.index, ('date', 'course', 'off', 'pos', 'comment'))); i = [cols.index(c) for c in NEED]; return [tuple(r[j] for j in i) for r in rows]
def cards():
    login = os.environ.get('RACING_API_USERNAME', ''), os.environ.get('RACING_API_PASSWORD', '')
    if not all(login): raise SystemExit('the two RACING_API secrets are missing')
    req = urllib.request.Request(API, headers={'Authorization': 'Basic ' + base64.b64encode(':'.join(login).encode()).decode(), 'User-Agent': 'horse-list', 'Accept': 'application/json'})
    try:
        d = json.loads(B.fetch(req, timeout=60))
    except urllib.error.HTTPError as e: raise SystemExit({401: 'the racecard site refused the login', 403: 'the racecard site refused access', 429: 'too many requests'}.get(e.code, f'the racecard site answered {e.code}'))
    return d['racecards']
def people(s):
    """A trainer's name as (surname, first initial) for each person on the licence, so 'J S Bolger' and 'Jim Bolger' agree."""
    out = set(); parts = [re.sub(r"[^A-Z ]", '', re.sub(r"[-.]", ' ', p.upper().replace("'", '').replace('’', ''))).split() for p in re.split(r'\s*(?:&|/|,|\band\b)\s*', re.sub(r'\(.*?\)', '', s), flags=re.I)]
    parts = [[w for w in p if w not in TITLE and w not in TAIL] for p in parts]; parts = [p for p in parts if p]
    for n, p in enumerate(parts):
        if len(p) == 1 or all(len(w) == 1 for w in p):   # 'J & T Gosden', 'Simon & Ed Crisford': borrow the next surname
            nxt = next((q for q in parts[n + 1:] if len(q) > 1), None)
            if nxt: out.add((nxt[-1], p[0][0])); continue
        out.add((p[-1], p[0][0] if len(p) > 1 else ''))
    return out
def same_yard(a, b):
    a, b = people(a), people(b)
    if not a or not b: return True      # no name, so no evidence of a move
    for s, i in a:
        for t, j in b:
            if s == t and (i == j or not i or not j or len(s) >= 5): return True
            if min(len(s), len(t)) >= 5 and (s.endswith(t) or t.endswith(s)): return True
    return False
def up_to_date(text, gap, known):
    """Does the racecard's 'days since last run' agree with the last run we hold, gap days ago? The site counts runs in today's code only and puts a
    later run in another code in brackets: '258', '258 (163F)', '(73P)'. Point-to-points (P) are not in our results. None = the card gives nothing to compare."""
    m = re.match(r'\s*(\d+)?\s*(?:\((\d+)\s*([A-Z]*)\))?', str(text or '')); own = m[1] and int(m[1]); other = m[2] and int(m[2])
    if own is None and other is None: return None
    if other is not None and m[3] == 'P': return gap >= other - 1 and (own is None or gap <= own + 1) if known else own is None or own >= gap
    days = other if other is not None else own
    return abs(days - gap) <= 1 if known else days >= gap
def history(rows, today):
    """Every GB and Irish run before today: horse -> [(date, course, code, won, held-up flag, trainer)], oldest first."""
    H = collections.defaultdict(dict); seen = {}; newest = ''
    for date, off, crs, typ, horse, dam, pos, com, tr in rows:
        if date >= today.isoformat(): continue
        if crs not in seen: seen[crs] = B.course(crs) if B.course(crs) in B.TRACKS else ''
        if not seen[crs]: continue
        com = (com or '').lower(); H[B.key(horse), dam_key(dam)][date, off] = (date[:10], seen[crs], code(typ), pos == '1', '-' if len(com) <= 5 else '1' if HELD.search(com) else '0', tr); newest = max(newest, date)
    return {k: [v[q] for q in sorted(v)] for k, v in H.items()}, newest
def pick(H, before, C, today, old={}):
    names = collections.defaultdict(list); info = collections.Counter(); yard = []; regs = []; ran = set(); first = []; second = []
    for k in H: names[k[0]].append(k)
    for k in before:
        if k not in H: names[k[0]].append(k)
    moves = collections.Counter(); horses = collections.defaultdict(set)        # licence handovers move many horses at once
    ykey = lambda t: '+'.join(sorted(s for s, _ in people(t)))
    for k, v in H.items():
        for a, b in zip(v, v[1:]):
            if (today - day(b[0])).days <= 60 and not same_yard(a[5], b[5]): moves[ykey(a[5]), ykey(b[5])] += 1
        for r in v:
            if (today - day(r[0])).days <= 120: horses[ykey(r[5])].add(k)
    cand = []; dcand = []
    for c in C:
        crs = B.course(c['course']); info['races'] += 1
        if crs not in B.TRACKS: info['races at unknown courses'] += 1; continue
        cd = code(c['type']); hc = bool(HCAP.search(c['race_name'] or ''))
        for r in c['runners']:
            info['runners'] += 1; k = (B.key(r['horse']), dam_key(r.get('dam') or ''))
            if k not in H and k not in before:
                alt = names.get(k[0], []); info['no earlier run found'] += not alt
                if not hc and (not alt or k[1]) and not re.search(r'\d', str(r.get('last_run') or '')): first.append(r['horse'])   # never raced in Britain or Ireland
                if len(alt) != 1 or k[1]: info['same name, different dam'] += bool(alt); continue
                k = alt[0]
            v = H.get(k, []); info['known horses'] += 1
            info['last run before ' + str(FIRST)] += not v; gap = (today - day(v[-1][0])).days if v else (today - D.date(FIRST, 1, 1)).days
            if up_to_date(r.get('last_run'), gap, v) is False: info['skipped: has run since our results'] += 1; ran.add(r['horse']); continue
            if not hc and len(v) + len(before.get(k, ({}, ''))[1]) == 1: second.append(r['horse'])      # one earlier run
            if v and gap <= 100 and r.get('trainer') and v[-1][5]:
                info['checked for a new yard'] += 1
                if not same_yard(v[-1][5], r['trainer']): cand.append((r['horse'], v[-1][5], r['trainer']))
            last = v[-1][5] if v else old.get(k, '')       # Dark Horses: a new trainer after any gap
            if last and r.get('trainer'):
                info['checked for Dark Horses'] += 1
                if not same_yard(last, r['trainer']): dcand.append((r['horse'], last, r['trainer']))
            if hc:
                wins, flags = before.get(k, ({}, '')); w = wins.get((crs, cd), 0) + sum(x[3] for x in v if (x[1], x[2]) == (crs, cd))
                f = [x for x in (flags + ''.join(x[4] for x in v))[-5:] if x != '-']; info['handicap runners'] += 1; info['handicap runners with 2+ wins here'] += w >= 2
                if w >= 2 and len(f) >= 2 and f.count('1') / len(f) >= .6: regs.append(r['horse'])
    today_moves = collections.Counter((ykey(a), ykey(b)) for _, a, b in cand)
    for h, a, b in cand:
        p = ykey(a), ykey(b); n = moves[p] + today_moves[p]
        if n >= 5 and n >= .5 * max(len(horses[p[0]]), 1): info['skipped: whole yard changed hands'] += 1
        else: yard.append(h)
    dark = list(first); dmoves = collections.Counter((ykey(a), ykey(b)) for _, a, b in dcand)
    for h, a, b in dcand:
        p = ykey(a), ykey(b); n = moves[p] + dmoves[p]
        if not (n >= 5 and n >= .5 * max(len(horses[p[0]]), 1)): dark.append(h)
    return yard, regs, info, ran, first, dark, second
def read_trainers():
    """The last trainer of every horse whose latest run was before FIRST."""
    return {(h, dam): t for h, dam, t in csv.reader(open(os.path.join(HERE, 'trainers_before.csv'), encoding='utf-8'))}
def read_before():
    out = {}
    for h, dam, wins, flags in csv.reader(open(os.path.join(HERE, 'cards_before.csv'), encoding='utf-8')):
        out[h, dam] = ({(c, d): int(n) for c, d, n in (w.split(':') for w in wins.split(';') if w)}, flags)
    return out
def names(): return dict(csv.reader(open(os.path.join(HERE, 'betfair_names.csv'), encoding='utf-8'))), lambda h: re.sub(r'\s+', ' ', re.sub(r'[^A-Za-z0-9 ]', '', B.strip(h))).strip()
def write(name, provider, bet, horses, market='WIN'):
    betfair, clean = names()
    new = sorted({betfair.get(B.key(h)) or clean(h) for h in horses}); out = os.path.join(OUTDIR, name)
    with open(out + '.tmp', 'w', encoding='utf-8', newline='') as f: f.write('Provider,SelectionName,MarketType,BetType\r\n' + ''.join(f'{provider},{h},{market},{bet}\r\n' for h in new))
    os.replace(out + '.tmp', out)
def drop(name, horses, betfair, clean):
    """Take today's runners that have run since our results out of a list built from older results: we no longer know their last run."""
    path = os.path.join(OUTDIR, name)
    if not horses or not os.path.exists(path): return 0
    lines = open(path, encoding='utf-8', newline='').read().split('\r\n'); gone = {betfair.get(B.key(h)) or clean(h) for h in horses}
    keep = [l for i, l in enumerate(lines) if not (i and l and l.split(',')[1] in gone)]
    if len(keep) < len(lines):
        with open(path + '.tmp', 'w', encoding='utf-8', newline='') as f: f.write('\r\n'.join(keep))
        os.replace(path + '.tmp', path)
    return len(lines) - len(keep)
def main(today):
    C = cards()
    if any(c['date'][:10] != today.isoformat() for c in C): raise SystemExit('the racecards are for another day')
    H, newest = history([r for y in range(FIRST, today.year + 1) for r in load(y)], today)
    if not newest: raise SystemExit('no results found')
    yard, regs, info, ran, first, dark, second = pick(H, read_before(), C, today, read_trainers()); print(f'results to {newest[:10]} |', ' | '.join(f'{k} {v}' for k, v in info.items())); print(f'New Yard {len(yard)} horses | Course Regulars {len(regs)} horses | First-Timers {len(first)} horses | Dark Horses {len(dark)} horses | Second Run {len(second)} horses')
    if len(first) > .3 * info['runners'] + 5: print('far too many first-timers: list left empty'); first = []; dark = []
    if len(dark) - len(first) > .12 * max(info['checked for Dark Horses'], 1) + 8: print('far too many new trainers for Dark Horses: list left empty'); dark = []
    if len(second) > .35 * info['runners'] + 5: print('far too many second-run horses: list left empty'); second = []
    if len(yard) > 25 or len(yard) > .06 * max(info['checked for a new yard'], 1) + 5: raise SystemExit('far too many new yards: trainer names are not matching')
    if len(regs) > 40: raise SystemExit('far too many course regulars')
    if info['runners'] >= 50 and info['known horses'] < .5 * info['runners']: raise SystemExit('too few horses recognised')
    write('new_yard.csv', 'NewYard', 'BACK', yard); write('course_regulars.csv', 'CourseRegulars', 'LAY', regs); write('first_timers.csv', 'FirstTimers', 'LAY', first, 'PLACE'); write('dark_horses.csv', 'DarkHorses', 'BACK', dark); write('debut_lays.csv', 'DebutLays', 'LAY', first); write('second_run_lays.csv', 'SecondRunLays', 'LAY', second); open(STAMP, 'w').write(today.isoformat() + '\n')
    print('taken off older lists because they have run since:', ' | '.join(f'{n} {drop(n, ran, *names())}' for n in ('chase_to_hurdles.csv', 'quiet_runs.csv')))
if __name__ == '__main__':
    target = D.date.fromisoformat(os.environ['TODAY']) if os.environ.get('TODAY') else D.datetime.now(D.timezone.utc).date() + D.timedelta(days=DAY == 'tomorrow')
    try: main(target)
    except BaseException:
        if not os.path.exists(STAMP) or open(STAMP).read().strip() != target.isoformat(): write('new_yard.csv', 'NewYard', 'BACK', []); write('course_regulars.csv', 'CourseRegulars', 'LAY', []); write('first_timers.csv', 'FirstTimers', 'LAY', [], 'PLACE'); write('dark_horses.csv', 'DarkHorses', 'BACK', []); write('debut_lays.csv', 'DebutLays', 'LAY', []); write('second_run_lays.csv', 'SecondRunLays', 'LAY', []); print('lists emptied')
        raise
