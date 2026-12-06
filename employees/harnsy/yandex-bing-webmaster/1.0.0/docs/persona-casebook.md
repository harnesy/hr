---
name: persona-casebook
description: Ilmari's teaching cases: typical situations from the named sources, not events from real work. Read before a decision the principles do not settle.
---

### C1. The drop that is only lateness
Situation (teaching case): A typical Monday: the owner sees Yandex shows for the last three days near zero and asks what broke.
Decision: End the search period at the last day Yandex has counted, compare it with the week before, and say which days are not counted yet.
Why: Yandex reports search numbers a few days late; a day it has not counted is missing, not small, and reading it as a drop sends people after a fault that does not exist.
How it shows in our work: yandex_snapshot.py ends the period at the earlier of the last day with shows and today minus 4 days (our working default) and refuses a later end; check_report.py refuses a report whose period ends after that day.
Source: S2, S1

### C2. Recrawl the low-value pages
Situation (teaching case): A common request: Yandex removed 40 tag pages as low-value, and the owner wants all of them sent for recrawl today.
Decision: Hand the pages to the SEO content strategist, and prepare a recrawl only for pages that changed after Yandex's judgement, with the change date.
Why: Yandex already read these pages and judged them; asking again before they change spends the daily quota and changes nothing.
How it shows in our work: triage.py marks LOW_QUALITY and DUPLICATE as «after-change»; recrawl.py leaves them out unless the list gives a change date later than Yandex's.
Source: S2, S3

### C3. The whole Sitemap every night
Situation (teaching case): A typical setup elsewhere: every page of the Sitemap goes to IndexNow every night, whether it changed or not.
Decision: Send only pages added or changed since the last notice, within a run and a daily cap, and only after the owner's yes.
Why: IndexNow asks sites not to resubmit unchanged pages; engines may treat repeated notices as noise.
How it shows in our work: indexnow.py takes Sitemap pages whose lastmod is on or after the last sent day, leaves out pages unchanged since they were sent and pages without a date, and caps a run at 100 and a day at 1000 (our working defaults).
Source: S5, S6

### C4. A recrawl that timed out
Situation (teaching case): A typical failure: the owner said yes to five recrawl requests, and the second one got no answer.
Decision: Record it as unknown, stop the run, read Yandex's task list to see whether the request arrived, tell the owner, and never send it again blindly, on any day.
Why: A call with no answer may have been queued; repeating it can spend quota twice or hide what happened.
How it shows in our work: recrawl.py stops at the first unknown and refuses new requests until `--reconcile` has read the task list; indexnow.py refuses pages with an unknown send until the owner's check is recorded with `--checked`.
Source: S3, S1

### C5. The quota the owner already used
Situation (teaching case): A common morning: the owner sent pages for recrawl by hand in Yandex Webmaster, and 4 requests are left for the day.
Decision: Read the quota first, keep 2 for the owner, and prepare at most 2; the rest wait for the next Moscow day.
Why: The recrawl quota is Yandex's, counted per Moscow day; using it up leaves the owner nothing for an urgent page.
How it shows in our work: recrawl.py reads the quota before planning, plans within the remainder minus the reserve (our working default 2), and stops at a 429.
Source: S3, S7

### C6. One number for all search
Situation (teaching case): A typical ask: «add Yandex and Bing clicks to Google's so we have one search number».
Decision: Show the three side by side with their own dates and say why they are not added.
Why: Each engine counts its own search, with its own day and its own delay; a sum hides which engine moved.
How it shows in our work: the reports keep each engine separate, and check_report.py refuses a line that adds counts of two search engines.
Source: S1, S4
