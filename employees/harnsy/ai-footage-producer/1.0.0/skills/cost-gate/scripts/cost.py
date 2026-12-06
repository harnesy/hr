#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Estimate what a shot list will cost, record the owner's budget OK, and report spend.

usage:
  python3 cost.py estimate <shots.json> --rates <rates.json> --out <work/estimate.json>
                  [--max-age-days 30] [--allow-example]
  python3 cost.py approve  --shots <shots.json> --estimate <work/estimate.json> --cap-usd <N>
                  --approver <who> --quote <the owner's words> --out <work/budget.json>
  python3 cost.py report   --budget <work/budget.json> --ledger <work/ledger.jsonl>

estimate  Reads per-second rates from a rates file you fill from each provider's current
          pricing page (with the date read). Nothing here knows a price. Per take:
          seconds x per_second + references x per_reference, at least "minimum", in the rate's
          unit (credits or USD), then in USD. A rates file marked "example" or older than
          --max-age-days (our working default: 30) is refused; --allow-example lets the example
          through for a dry run, and every line then says EXAMPLE RATES.
approve   Run only after the owner said yes to this estimate and this cap. Records who, their
          words, the cap, and the SHA-256 of the shot list and the estimate, so a changed shot
          list needs a new OK. Refuses a cap below the estimate and an estimate built on example
          rates (except with --dry-run-only, which marks the budget as good for dry runs only).
report    Estimated against actual cost per call from the ledger that generate writes, the total
          committed against the cap, and calls whose cost is not known yet.

Sends nothing anywhere. Exit code: 0 ok, 1 usage error, 3 refused (stale or example rates, a
missing rate, cap below the estimate), 4 the ledger is over the cap.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import sys

AUDIO_DEFAULT = {'veo3.1': True, 'veo3.1_fast': True, 'gemini-omni-1.2-flash': True}


def die(msg, code=1):
    print(msg); sys.exit(code)


def sha(path):
    with open(path, 'rb') as f:
        return hashlib.sha256(f.read()).hexdigest()


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        die(f'cannot read {path}: {e}')


def shot_facts(s):
    return {'audio': s.get('audio', AUDIO_DEFAULT.get(s.get('model'), False)),
            'resolution': s.get('resolution', '720p'), 'mode': s.get('mode', 'text'),
            'ratio': s.get('ratio'), 'aspect': s.get('aspect', '16:9')}


def find_rate(rates, s):
    facts = shot_facts(s)
    for r in rates:
        if r.get('provider') == s.get('provider') and r.get('model') == s.get('model'):
            if all(facts.get(k) == v for k, v in (r.get('when') or {}).items()):
                return r
    return None


def write_new(path, data, inputs):
    ap = os.path.abspath(path)
    if any(ap == os.path.abspath(i) for i in inputs):
        die(f'refusing to write over an input file: {path}')
    os.makedirs(os.path.dirname(ap), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
        f.write('\n')


def estimate(o):
    shots, rates = load(o.shots), load(o.rates)
    example = bool(rates.get('example'))
    if example and not o.allow_example:
        die('the rates file is marked "example": fill it from the providers\' pricing pages first '
            '(or pass --allow-example for a dry run that spends nothing)', 3)
    stale = []
    today = dt.date.today()
    for r in rates.get('rates', []):
        try:
            age = (today - dt.date.fromisoformat(r.get('read_on') or rates.get('read_on'))).days
        except (TypeError, ValueError):
            die(f'rate {r.get("provider")}/{r.get("model")}: no valid "read_on" date', 3)
        if age > o.max_age_days:
            stale.append(f'{r.get("provider")}/{r.get("model")} read {age} days ago')
    if stale:
        die('rates too old, read the pricing pages again: ' + '; '.join(stale), 3)
    lines, missing, total = [], [], 0.0
    for s in shots.get('shots', []):
        r = find_rate(rates.get('rates', []), s)
        if r is None:
            missing.append(f'{s.get("id")} ({s.get("provider")}/{s.get("model")}, {shot_facts(s)})')
            continue
        refs = len(s.get('references') or [])
        units = s['seconds'] * float(r['per_second']) + refs * float(r.get('per_reference', 0))
        units = max(units, float(r.get('minimum', 0)))
        usd = units * float(r.get('usd_per_unit', 1)) if r.get('unit') != 'usd' else units
        takes = s.get('takes', 1)
        lines.append({'shot': s['id'], 'provider': s['provider'], 'model': s['model'], 'seconds': s['seconds'],
                      'references': refs, 'takes': takes, 'unit': r.get('unit'), 'units_per_take': round(units, 4),
                      'usd_per_take': round(usd, 4), 'usd_total': round(usd * takes, 4),
                      'usd_per_unit': float(r.get('usd_per_unit', 1)) if r.get('unit') != 'usd' else 1.0,
                      'usd_per_million_output_tokens': r.get('usd_per_million_output_tokens'),
                      'rate_source': r.get('source'), 'rate_read_on': r.get('read_on') or rates.get('read_on')})
        total += usd * takes
    if missing:
        die('no rate in the rates file for: ' + '; '.join(missing), 3)
    out = {'project': shots.get('project'), 'made_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
           'shots_sha256': sha(o.shots), 'rates_sha256': sha(o.rates), 'rates_example': example,
           'currency': 'USD', 'lines': lines, 'total_usd': round(total, 4)}
    write_new(o.out, out, [o.shots, o.rates])
    mark = '  EXAMPLE RATES, not a price' if example else ''
    print(f'{"shot":<6} {"provider/model":<34} {"s":>3} {"takes":>5} {"per take":>10} {"total":>10}')
    for ln in lines:
        print(f'{ln["shot"]:<6} {ln["provider"] + "/" + ln["model"]:<34} {ln["seconds"]:>3} {ln["takes"]:>5} '
              f'{ln["usd_per_take"]:>10.2f} {ln["usd_total"]:>10.2f}{mark}')
    print(f'total, every planned take: USD {total:.2f}{mark}')
    print('rates read on: ' + ', '.join(sorted({ln["rate_read_on"] for ln in lines})) + f'; wrote {o.out}')
    return 0


def approve(o):
    est = load(o.estimate)
    if est.get('shots_sha256') != sha(o.shots):
        die('the shot list changed after this estimate: estimate again and ask again', 3)
    if est.get('rates_example') and not o.dry_run_only:
        die('this estimate uses example rates: it cannot back a budget for paid calls', 3)
    if o.cap_usd < est['total_usd']:
        die(f'cap USD {o.cap_usd:.2f} is below the estimate USD {est["total_usd"]:.2f}: '
            'ask the owner to raise the cap or cut shots or takes, then estimate again', 3)
    if not o.quote.strip() or not o.approver.strip():
        die('approve needs the approver and their words (--approver, --quote)')
    if os.path.exists(o.out):
        die(f'{o.out} exists: write the new budget under another name', 3)
    budget = {'approved_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
              'approver': o.approver, 'quote': o.quote, 'cap_usd': o.cap_usd,
              'dry_run_only': bool(o.dry_run_only or est.get('rates_example')),
              'shots_sha256': est['shots_sha256'], 'estimate_sha256': sha(o.estimate),
              'estimate_total_usd': est['total_usd'],
              'shots': {ln['shot']: {k: ln.get(k) for k in ('takes', 'usd_per_take', 'provider', 'model', 'unit',
                                                            'usd_per_unit', 'usd_per_million_output_tokens')}
                        for ln in est['lines']}}
    write_new(o.out, budget, [o.shots, o.estimate])
    print(f'budget recorded: cap USD {o.cap_usd:.2f}, estimate USD {est["total_usd"]:.2f}, approved by {o.approver}'
          + (' (DRY RUNS ONLY)' if budget['dry_run_only'] else '') + f'; wrote {o.out}')
    return 0


def ledger_state(path):
    """Latest event per shot/take. Committed spend counts unknown and running calls at their estimate."""
    state = {}
    if os.path.exists(path):
        with open(path, encoding='utf-8') as f:
            for line in f:
                if line.strip():
                    e = json.loads(line)
                    state.setdefault((e['shot'], e['take']), []).append(e)
    return state


def committed(events):
    last = events[-1]
    if last['event'] == 'dry-run':
        return 0.0, True
    if last.get('actual_usd') is not None:
        return float(last['actual_usd']), True
    est = max([float(e.get('est_usd') or 0) for e in events] + [float(e.get('provider_est_usd') or 0) for e in events])
    return est, False


def report(o):
    budget = load(o.budget)
    state = ledger_state(o.ledger)
    print(f'{"shot/take":<12} {"last event":<11} {"estimate":>9} {"provider est":>12} {"actual":>9}  note')
    total, unknown = 0.0, 0
    for (shot, take), ev in sorted(state.items()):
        c, known = committed(ev)
        total += c
        unknown += 0 if known else 1
        last = ev[-1]
        est = max(float(e.get('est_usd') or 0) for e in ev)
        pe = max(float(e.get('provider_est_usd') or 0) for e in ev)
        act = '' if last.get('actual_usd') is None else f'{last["actual_usd"]:.2f}'
        print(f'{shot + "/t" + str(take):<12} {last["event"]:<11} {est:>9.2f} {pe:>12.2f} {act:>9}  {last.get("note", "")}')
    cap = float(budget['cap_usd'])
    print(f'committed USD {total:.2f} of cap USD {cap:.2f}; remaining USD {cap - total:.2f}'
          + (f'; {unknown} call(s) counted at their estimate until the actual cost is known' if unknown else ''))
    return 4 if total > cap + 1e-9 else 0


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ('-h', '--help'):
        print(__doc__.strip()); return 0 if len(sys.argv) > 1 else 1
    cmd = sys.argv[1]
    ap = argparse.ArgumentParser(prog=f'cost.py {cmd}')
    if cmd == 'estimate':
        ap.add_argument('shots'); ap.add_argument('--rates', required=True); ap.add_argument('--out', required=True)
        ap.add_argument('--max-age-days', type=int, default=30); ap.add_argument('--allow-example', action='store_true')
        return estimate(ap.parse_args(sys.argv[2:]))
    if cmd == 'approve':
        ap.add_argument('--shots', required=True); ap.add_argument('--estimate', required=True)
        ap.add_argument('--cap-usd', type=float, required=True); ap.add_argument('--approver', required=True)
        ap.add_argument('--quote', required=True); ap.add_argument('--out', required=True)
        ap.add_argument('--dry-run-only', action='store_true')
        return approve(ap.parse_args(sys.argv[2:]))
    if cmd == 'report':
        ap.add_argument('--budget', required=True); ap.add_argument('--ledger', required=True)
        return report(ap.parse_args(sys.argv[2:]))
    die(f'unknown command {cmd!r}')


if __name__ == '__main__':
    sys.exit(main())
