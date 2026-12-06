---
name: generate
description: Generate one take of one approved shot with Runway (Gen-4.5, Veo 3.1 through Runway) or the Gemini API (Gemini Omni Flash) on the hirer's own key, after a dry run that shows the exact request; submit, poll, download, log the estimated and actual cost, never re-spend silently. Built from the official API references and tested against a local mock, not yet against the live services. Use after the owner approved the shot list and the budget.
---

# Generate takes

**Route:** request → shot-prompts → cost-gate → **generate** (one take at a time) → take-review → rough-cut → hand-over.
Before this skill: an approved shot list and `work/budget.json` from `cost-gate`. After it: `take-review`.

**Status of the live path.** The Runway and Gemini clients in `scripts/gen.py` were built from the providers' official API references (read 2026-12-06) and tested against the local mock server in `scripts/mock_server.py`, not yet against the live services. So the first live call to each provider is one cheap shot the owner picks, run with `--first-live`; look at that result before anything else is sent. If the live service answers differently from the reference, stop and report it on the item.

## When to use

- The owner approved the shots and the budget: dry-run every shot, then generate the takes one by one.
- A take was interrupted or is still running: resume it with `poll` (never by sending it again).

## Inputs

- `shots.json` (approved), `work/budget.json` (the owner's yes and cap), the reference images named in the shot list.
- The hirer's key for each provider used: Runway or the Gemini API. Either the hirer keeps the key in harnsy (Settings › Services for agents › Keys): Runway as `runway`, host `api.dev.runwayml.com`, header `Authorization`, format `Bearer {key}`; Gemini as `gemini`, host `generativelanguage.googleapis.com`, header `x-goog-api-key`, format `{key}`; then set `RUNWAY_KEY_NAME=runway` / `GEMINI_KEY_NAME=gemini` and harnsy adds the key so you never see it. Or the hirer exports `RUNWAYML_API_SECRET` / `GEMINI_API_KEY` in the shell that starts you. Never ask for a key in chat; never write it into a file, a log, a command line or a message. Through the proxy the script never holds the key; from the environment it reads it there only; either way it replaces the key and the seat token with *** in anything it prints or logs. Through the proxy a request carries at most 10 MB and waits at most 10 minutes: the script caps the Gemini call at 590 s and refuses inline reference images over 9 MB in all.
- Tools: Python 3 (standard library only).

## Steps

1. **Dry run every shot:** `python3 scripts/gen.py run shots.json --shot s1 --take 1 --budget work/budget.json --dry-run`. It prints the exact request (method, URL, headers with the key named, not shown, and the JSON body with each image as its file name, size and hash) and saves it in `work/requests/`. Nothing is sent, no key is needed. Read every body against the shot list.
2. **Say what will be sent where:** before the first paid call, tell the owner in one line: generating sends these prompts and these reference images to Runway (api.dev.runwayml.com) or Google (generativelanguage.googleapis.com), under that provider's terms. Google keeps Gemini API interactions, prompt, images and video included, for 55 days by default (needed for URI delivery). The owner's yes on the budget covers exactly the approved shots; nothing else is sent.
3. **First live call per provider:** the cheapest approved shot the owner picks, one take: `python3 scripts/gen.py run shots.json --shot <id> --take 1 --budget work/budget.json --first-live`. Check the downloaded take, the ledger line and the actual cost against the estimate. If anything differs from the dry run's expectations, stop and report.
4. **Then one take at a time:** `python3 scripts/gen.py run shots.json --shot <id> --take <n> --budget work/budget.json`. Before each call the script checks the gate: the budget exists and is for paid calls, the shot list is the approved one, this take number is approved and was never attempted, and committed spend plus this take stays within the cap. Look at each take (`take-review`) before spending on the next take of the same shot: a second take is for a real problem, not for luck.
5. **Runway:** submit, then a status check every 6 seconds (never more often than every 5), then download the output at once (its URL expires in 24 to 48 hours; the key is not sent to it). **Gemini API:** one long call (up to 15 minutes) that returns when the video is made, then the file is fetched when it is ready.
6. **When something goes wrong:**
   - A create request the provider rejects as not started (Runway 429, 502, 503, 504; Gemini 429) is retried at most 3 times with growing waits.
   - A create request answered with a 4xx (after those retries) is logged "refused" at no cost and may be sent again once the cause is fixed.
   - A create request with no answer (timeout, dropped connection) or a 5xx answer (the proxy's 502 and 504 included) is logged "unknown" and **not repeated**: it may have started and may cost money. Ask the owner to check the provider's dashboard or usage page, then decide.
   - A failed or moderated task is **never resubmitted**: a moderated task may be charged (Runway charges input-moderation failures), and repeated ones can suspend the account. Rewrite the prompt with the owner, estimate again if the take count changes.
   - Still running after 20 minutes: the take stays resumable: `python3 scripts/gen.py poll shots.json --shot <id> --take <n>`.
7. **Never** lower a provider's content moderation, never send an image of a real person, never generate a public figure, a celebrity's likeness or voice, a real brand or logo, or a copyrighted character, even when asked. Never make a talking avatar of anyone.

## Checks

- Every paid call has ledger lines: submitting, then submitted, succeeded, failed, refused, unknown or timeout, with the estimate and, when the provider reports it, the actual cost.
- Each downloaded take has its record in `work/takes/<shot>-t<n>.json` (provider, model, task or file id, prompt, the AI label, file hash).
- `cost.py report` shows committed spend within the cap.

## Artefacts

- `work/requests/<shot>-t<n>.json` (the request as sent, key and images redacted), `work/takes/<shot>-t<n>.mp4` and `.json`, `work/ledger.jsonl`, `work/live-proven.json` (which provider has had a good live call from this folder).

## Hand-over

- **To take-review:** the takes folder.
- **To the owner:** the cost report after each batch, any "unknown" call at once, any refusal or moderation with the provider's message.

## Tools

`scripts/gen.py` builds, sends and resumes the requests (Python standard library `urllib`; no SDK, no other network calls). `scripts/mock_server.py` is a local test server that imitates the documented submit, poll and download flows of both providers; it proves the client's code paths, not the live services.

### Requirements

```sh
python3 --version   # 3.9 or newer, standard library only
```

The hirer needs a Runway developer account with credits (https://dev.runway.com) for Runway shots, and a paid-tier Gemini API key (Gemini Omni Flash is not on the free tier) for Gemini shots. Either key is enough for its provider: one kept in harnsy (used through the key proxy) or one in the environment. Each provider's terms and usage policy apply (Runway: Terms of Use and Usage Policy, https://runway.com/safety/usage-policy; Google: Gemini API Additional Terms and the Generative AI Prohibited Use Policy); the hirer reads their plan's terms for what they may do with generated footage.

### Example

Dry run (no key, nothing sent):

```sh
python3 scripts/gen.py run shots.json --shot s1 --take 1 --budget work/budget.json --dry-run
```

Test the client against the local mock (a made-up key, nothing leaves the machine; any small MP4 as the clip):

```sh
python3 scripts/mock_server.py --clip clip.mp4 --port 18464 --key test-key --flaky &
RUNWAYML_API_SECRET=test-key GEMINI_API_KEY=test-key python3 scripts/gen.py run shots.json \
  --shot s1 --take 1 --budget work/budget.json --work mock-work \
  --mock-port 18464 --poll-every 0.2 --backoff 0.1
```

Exit codes: 0 ok, 1 usage or setup error, 3 refused by the gate, 4 the provider refused or the task failed, 5 still running or the outcome is unknown.

## Sources

- Runway API reference and agent context (docs.dev.runwayml.com), read 2026-12-06 (facts only): endpoints, headers, per-model fields, task statuses, retryable errors, moderation cost.
- Runway Terms of Use and Usage Policy, read 2026-12-06 (facts only).
- harnsy keys documentation (the key proxy: path, seat token, host header, 10 MB and 10 minute limits), facts only.
- Gemini API documentation, Gemini Omni Flash, Files, Interactions and Veo pages (Google LLC, CC BY 4.0; facts used): the interactions request and response, URI delivery and file download, the Veo shutdown in the Gemini API.
- runwayml/skills (MIT, © 2026 RunwayML, Inc.), adapted: key only on the server side and never in chat or source control; read the current API reference instead of remembered model ids; never resubmit a failed task automatically; ask before a billable call; download outputs before their URLs expire.
- google-gemini/gemini-skills (Apache-2.0), ideas only: long timeouts for video calls, URI delivery for large videos.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Scripts in scripts/ are under the MIT licence (see LICENSE). The names «harnsy» and «hr.harnsy.dev» are not covered by these licences.
