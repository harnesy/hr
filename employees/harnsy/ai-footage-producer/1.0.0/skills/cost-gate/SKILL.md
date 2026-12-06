---
name: cost-gate
description: Estimate what an approved shot list will cost from a rates file filled from each provider's current pricing page, record the owner's yes and spend cap, and report estimated against actual spend from the ledger. Use before any paid generation call, after the shot list or the takes change, and whenever the owner asks what has been spent.
---

# Cost gate

**Route:** request → shot-prompts → **cost-gate** (estimate, owner's OK) → generate (checks the gate before every call) → take-review → rough-cut → **cost-gate** (report) → hand-over.
Before this skill: an approved shot list (`shot-prompts`). After it: `generate`.

## When to use

- The owner approved the shots: estimate the cost and ask for a yes on the budget and a spend cap.
- The shot list, the takes or the models changed: estimate again and ask again (the old OK no longer matches).
- The owner asks what has been spent, or the work is handed over: report.

## Inputs

- `shots.json`, approved.
- A rates file: per-second rates you copy from each provider's current pricing page, with the date you read it. Start from `scripts/rates.example.json`, which holds placeholders only, and is refused for any real estimate.
- The owner's answer: yes or no, and a cap in USD.
- Tools: Python 3 (standard library only).

## Steps

1. **Fill the rates.** Open each provider's pricing page (Runway: https://docs.dev.runwayml.com/guides/pricing ; Gemini API: https://ai.google.dev/gemini-api/docs/pricing), copy the per-second rate of every model and variant the shot list uses into `work/rates.json` (credits with their dollar value, or USD), with `source` and `read_on`, and set `"example": false`. Add `per_reference` or `minimum` where the page charges them, and `usd_per_million_output_tokens` where the price is per token, so the actual cost can be computed. Never type a price from memory; if a rate is missing or unclear, ask instead of guessing.
2. **Estimate:** `python3 scripts/cost.py estimate shots.json --rates work/rates.json --out work/estimate.json`. Rates older than 30 days (our working default) are refused: read the pages again.
3. **Ask the owner** with the estimate table: the total for every planned take, the per-shot cost, the rates' dates and sources, and the plain line that every paid call goes to the provider on their own key and is billed by that provider. Ask for a yes and a spend cap in USD. Suggest a cap with room for one extra take of the costliest shot; the owner decides.
4. **Record the yes** only after the owner said it, quoting their words: `python3 scripts/cost.py approve --shots shots.json --estimate work/estimate.json --cap-usd <cap> --approver "<name>" --quote "<their words>" --out work/budget.json`. It refuses a cap below the estimate and an estimate built on example rates.
5. **During generation** `generate` checks `work/budget.json` and `work/ledger.jsonl` before every call and refuses a call that would pass the cap, a take number the owner did not approve, or a changed shot list.
6. **Report:** `python3 scripts/cost.py report --budget work/budget.json --ledger work/ledger.jsonl`: per call the estimate, the provider's own estimate, the actual cost, and committed spend against the cap. A call whose actual cost is not reported counts at its estimate.
7. **Near the cap** (our working default: less than one take of the costliest remaining shot left), stop and ask the owner before anything else is generated.

## Checks

- No estimate on example or stale rates; every rate has a source and a date.
- `work/budget.json` exists, quotes the owner, and matches the current shot list.
- The report's committed spend is at or under the cap; exit 4 means over: stop and tell the owner.

## Artefacts

- `work/rates.json`, `work/estimate.json`, `work/budget.json`, `work/ledger.jsonl` (written by `generate`), the report text.

## Hand-over

- **To the owner:** the estimate for a yes; the report at the end and on request.
- **To the video editor:** the cost line in the rough-cut hand-over note.

## Tools

`scripts/cost.py` estimates, records the approval and reports. `scripts/rates.example.json` shows the rates file's shape with placeholder numbers. Nothing here sends anything anywhere or knows any price.

### Requirements

```sh
python3 --version   # 3.9 or newer, standard library only
```

### Example

A dry run on the example rates (allowed only for dry runs; nothing is spent):

```sh
cp scripts/rates.example.json work/rates.json
python3 scripts/cost.py estimate shots.json --rates work/rates.json --out work/estimate.json --allow-example
python3 scripts/cost.py approve --shots shots.json --estimate work/estimate.json --cap-usd 10 \
  --approver "Owner" --quote "Yes, dry runs only" --out work/budget.json --dry-run-only
python3 scripts/cost.py report --budget work/budget.json --ledger work/ledger.jsonl
```

Exit codes: 0 ok, 1 usage error, 3 refused (example or stale rates, a missing rate, a cap below the estimate, a changed shot list), 4 over the cap.

## Sources

- Runway pricing page and Gemini API pricing page, read 2026-12-06 (facts only): prices are per second of output, in credits or by output tokens; minimums and per-reference charges exist. No price is shipped as fact.
- runwayml/skills (MIT), ideas in our own words: never state a price from memory; a live call is billable and runs only with approval.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
