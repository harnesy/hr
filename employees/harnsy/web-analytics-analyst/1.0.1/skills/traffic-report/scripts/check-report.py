#!/usr/bin/env python3
"""Check a traffic report before it goes to the owner. Reads only; changes nothing.

  check-report.py out/report-YYYY-MM-DD.md

Refuses (exit 1) when:
  - a marked place [ANALYST: ...] is still in it;
  - a required section is missing: In short, Data health and caveats, Suggested next steps, Changes that need
    your yes, How these numbers were read;
  - a number in "In short" or "Suggested next steps" is not found anywhere in the tables (every number must
    come from the data, not from memory; dates and step numbers are skipped);
  - it holds something that looks like a secret (an access token, a private key, an API key) or an e-mail address;
  - a line adds or subtracts counts of two different tools (e.g. sessions plus Search Console clicks).
Prints "ok" and exit 0 otherwise.
Python 3.9+ standard library only. MIT licence (see LICENSE).
"""
import re, sys

REQUIRED = ["## In short", "## Data health and caveats", "## Suggested next steps", "### Changes that need your yes",
            "## How these numbers were read"]
SECRET = [(r"ya29\.[0-9A-Za-z_-]{10,}", "a Google access token"), (r"-----BEGIN [A-Z ]*PRIVATE KEY", "a private key"),
          (r"AIza[0-9A-Za-z_-]{30,}", "a Google API key"), (r"\"private_key\"", "a credential file's field"),
          (r"(?i)\b(bearer|oauth)\s+[0-9A-Za-z._-]{20,}", "a bearer token"),
          (r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "an e-mail address")]
DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
NUM = re.compile(r"(?<![\w.])[-+]?\d[\d ]*(?:\.\d+)?%?")
MIX = re.compile(r"(?i)(sessions|visits|users|views).{0,40}[+]\s*.{0,40}(search console|clicks|impressions)|"
                 r"(search console|clicks|impressions).{0,40}[+]\s*.{0,40}(sessions|visits|users|views)")


def section(text, head):
    i = text.find(head)
    if i < 0:
        return ""
    j = text.find("\n## ", i + len(head))
    return text[i:j if j > 0 else len(text)]


def numbers(s):
    s = DATE.sub(" ", s)
    s = re.sub(r"^\s*\d+\.\s", " ", s, flags=re.M)  # numbered list markers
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
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    try:
        text = open(sys.argv[1], encoding="utf-8").read()
    except OSError as e:
        sys.exit(f"error: cannot read {sys.argv[1]}: {e}")
    bad = []
    if "[ANALYST" in text:
        bad.append(f"{text.count('[ANALYST')} marked place(s) [ANALYST: ...] still to write")
    bad += [f"missing section: {h}" for h in REQUIRED if h not in text]
    data = text
    for head in ("## In short", "## Suggested next steps", "## What moved and the likely why"):
        data = data.replace(section(text, head), "")  # the written parts are checked against the data, not themselves
    tables = "\n".join(l for l in data.splitlines() if l.startswith(("|", "- ", "Base")))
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
    for i, line in enumerate(text.splitlines(), 1):
        if MIX.search(line) and not line.startswith("|"):
            bad.append(f"line {i}: adds counts of two different tools; show them side by side instead")
    if bad:
        print("fix:\n  " + "\n  ".join(bad))
        sys.exit(1)
    print("ok")


if __name__ == "__main__":
    main()
