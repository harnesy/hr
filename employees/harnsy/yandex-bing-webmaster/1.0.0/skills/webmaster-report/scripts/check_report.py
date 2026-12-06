#!/usr/bin/env python3
"""Check a Yandex or Bing webmaster report before it goes to the owner. Reads only; changes nothing.

  check_report.py out/yandex-weekly-YYYY-MM-DD.md --snapshot work/snapshots/yandex-YYYY-MM-DD.json

Refuses (exit 1) when:
  - a marked place [SPECIALIST: ...] is still in it;
  - a required section is missing: In short, Flags, Hand-overs, Suggested next steps, Changes that need your yes,
    How these numbers were read;
  - the "Search period:" line does not match the snapshot's period, or that period ends after the last day the
    search engine had data for (late days would read as a drop);
  - a number in "In short" or "Suggested next steps" is in no table or list of the report (numbers come from the
    data, not from memory; dates and list markers are skipped);
  - a line adds Yandex, Bing or Google counts together (each engine counts its own search; show them side by side);
  - it holds something that looks like a secret (an OAuth token, an API key, a private key) or an e-mail address.
Prints "ok" and exit 0 otherwise. Python 3 standard library only. MIT licence (see LICENSE).
"""
import argparse
import json
import re
import sys

REQUIRED = ["## In short", "## Flags", "## Hand-overs", "## Suggested next steps", "### Changes that need your yes",
            "## How these numbers were read"]
SECRET = [(r"(?i)\boauth\s+[0-9A-Za-z._-]{20,}", "an OAuth token"), (r"\by0_[0-9A-Za-z_-]{20,}", "a Yandex OAuth token"),
          (r"(?i)apikey=[0-9A-Za-z]{16,}", "a Bing API key in an address"), (r"-----BEGIN [A-Z ]*PRIVATE KEY", "a private key"),
          (r"(?i)\bbearer\s+[0-9A-Za-z._-]{20,}", "a bearer token"),
          (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "an e-mail address")]
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUM = re.compile(r"(?<![\w.])[-+]?\d[\d ]*(?:\.\d+)?%?")
ENG = r"(yandex|bing|google|search console)"
MIX = re.compile(rf"(?i){ENG}\b.{{0,60}}\+\s*.{{0,60}}\b{ENG}")


def section(text, head):
    i = text.find(head)
    if i < 0:
        return ""
    j = text.find("\n## ", i + len(head))
    return text[i:j if j > 0 else len(text)]


def numbers(s):
    s = DATE.sub(" ", s)
    s = re.sub(r"^\s*\d+\.\s", " ", s, flags=re.M)
    out = set()
    for m in NUM.findall(s):
        v = m.replace(" ", "").lstrip("+")
        if v.rstrip("%"):
            out.add(v)
    return out


def norm(v):
    neg = v.startswith("-")
    core = v.lstrip("-").rstrip("%")
    try:
        x = float(core)
    except ValueError:
        return {v}
    forms = {core, f"{x:g}", f"{x:.1f}"}
    if x.is_integer():
        forms.add(str(int(x)))
    return {("-" if neg else "") + s for s in forms} | forms


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("report")
    ap.add_argument("--snapshot", required=True, help="the snapshot the report was rendered from")
    a = ap.parse_args()
    try:
        text = open(a.report, encoding="utf-8").read()
        snap = json.load(open(a.snapshot, encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"error: cannot read the report or the snapshot: {e}")
    bad = []
    if "[SPECIALIST" in text:
        bad.append(f"{text.count('[SPECIALIST')} marked place(s) [SPECIALIST: ...] still to write")
    bad += [f"missing section: {h}" for h in REQUIRED if h not in text]

    per = snap.get("search_period") or snap.get("period")
    line = next((l for l in text.splitlines() if l.startswith("Search period:")), "")
    if per:
        want = f"{per['current'][0]}..{per['current'][1]} vs {per['previous'][0]}..{per['previous'][1]}"
        if want not in line:
            bad.append(f"the Search period line does not match the snapshot ({want})")
        if per["current"][1] > per.get("last_data_date", "9999"):
            bad.append(f"the period ends {per['current'][1]}, after the last day with data {per['last_data_date']}")
    elif not line:
        bad.append("no Search period line")

    data = text
    for head in ("## In short", "## Suggested next steps"):
        data = data.replace(section(text, head), "")
    tables = "\n".join(l for l in data.splitlines() if l.startswith(("|", "- ", "Recrawl", "External", "Pages that", "Bing URL", "Weeks")))
    have = set()
    for v in numbers(tables):
        have |= norm(v)
    for head in ("## In short", "## Suggested next steps"):
        for v in sorted(numbers(section(text, head).split("\n", 1)[-1])):
            if not (norm(v) & have):
                bad.append(f"{head[3:]}: the number {v} is not in any table or list of the report")
    for pat, what in SECRET:
        if re.search(pat, text):
            bad.append(f"looks like {what}: remove it")
    for i, l in enumerate(text.splitlines(), 1):
        if MIX.search(l) and not l.startswith("|"):
            bad.append(f"line {i}: adds counts of two search engines; show them side by side instead")
    if bad:
        print("\n".join("refused: " + b for b in bad))
        sys.exit(1)
    print("ok")


if __name__ == "__main__":
    main()
