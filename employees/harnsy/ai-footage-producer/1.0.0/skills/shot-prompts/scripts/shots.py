#!/usr/bin/env python3
# Copyright (c) 2026 Pavel Buchnev (harnsy)
# SPDX-License-Identifier: MIT
"""Check a shot list for generated footage and write the review page the owner approves.

usage:
  python3 shots.py check  <shots.json>
  python3 shots.py review <shots.json> --out <work/shots-review.md>

check   Required fields, unique shot ids, durations, ratios and resolutions the model takes
        (a table read from the providers' API references on 2026-12-06; an unknown model is a
        warning: look its fields up before use), prompt length, reference images (file exists,
        the hirer owns it, small enough to send inline), a "does not show" list on every shot,
        an AI label, and a content screen of prompts and on-screen text for words that point to
        a real person, a public figure, a likeness, a brand, a logo or a copyrighted character.
        A screen hit is an error: rewrite the prompt; the owner cannot wave it through.
review  A Markdown page for the owner: one row per shot (seconds, provider, model, takes,
        prompt, references, what it does not show) and, per provider, exactly what will be sent
        to it (prompt text and which reference images) once the owner approves.

The script reads only the shot list and the reference files it names; it sends nothing.
Exit code: 0 ok (warnings may be printed), 1 usage error, 3 the shot list has errors.
"""
import json
import os
import re
import sys

# Model fields as published in the providers' API references, read 2026-12-06.
# Runway: https://docs.dev.runwayml.com/api.md ; Gemini Omni Flash: https://aistudio.google.com/docs/omni.md
MODELS = {
    ('runway', 'gen4.5'): {
        'modes': {'text', 'image'},
        'ratios': {'text': {'1280:720', '720:1280'},
                   'image': {'1280:720', '720:1280', '1104:832', '960:960', '832:1104', '1584:672'}},
        'durations': set(range(2, 11)), 'prompt_max': 1000, 'positions': {'first'},
        'audio': False, 'negative': False},
    ('runway', 'gen4_turbo'): {
        'modes': {'image'},
        'ratios': {'image': {'1280:720', '720:1280', '1104:832', '960:960', '832:1104', '1584:672'}},
        'durations': set(range(2, 11)), 'prompt_max': 1000, 'positions': {'first'},
        'audio': False, 'negative': False},
    ('runway', 'veo3.1'): {
        'modes': {'text', 'image'},
        'ratios': {'text': {'1280:720', '720:1280', '1080:1920', '1920:1080'},
                   'image': {'1280:720', '720:1280', '1080:1920', '1920:1080'}},
        'durations': {4, 6, 8}, 'prompt_max': 1000, 'positions': {'first', 'last'},
        'audio': True, 'negative': True},
    ('runway', 'veo3.1_fast'): {
        'modes': {'text', 'image'},
        'ratios': {'text': {'1280:720', '720:1280', '1080:1920', '1920:1080'},
                   'image': {'1280:720', '720:1280', '1080:1920', '1920:1080'}},
        'durations': {4, 6, 8}, 'prompt_max': 1000, 'positions': {'first', 'last'},
        'audio': True, 'negative': True},
    ('gemini', 'gemini-omni-1.2-flash'): {
        'modes': {'text', 'image'},
        'aspects': {'16:9', '9:16'}, 'resolutions': {'360p', '720p', '1080p', '4k'},
        'durations': set(range(3, 16)), 'prompt_max': None, 'positions': {'first', 'last', 'reference'},
        'audio': True, 'negative': False, 'max_refs': 6},
}
PROVIDERS = {'runway', 'gemini'}
INLINE_MAX = 3_300_000          # bytes of a reference sent inline (Runway: 5 MB data URI = about 3.3 MB file)
IMAGE_EXT = {'.jpg', '.jpeg', '.png', '.webp'}
DEFAULT_EXCLUSIONS = ['real or identifiable people', 'brand names or logos', 'copyrighted characters']

# Words that point to a real person, a likeness, a brand or a protected character. Not a complete
# list: it catches the common slips; the agent and the owner still read every prompt.
SCREEN = [
    r'celebrit\w*', r'famous', r'public figure', r'look-?alike', r'likeness', r'deep ?fake\w*',
    r'in the style of [A-Z]\w+', r'(?:president|prime minister|senator|ceo of|founder of)\b',
    r'(?:actor|actress|singer|rapper|influencer|youtuber|athlete|footballer)\b', r'\bvoice of\b',
    r'\blogo\w*', r'trademark\w*', r'\bbrand(?:ed|s)?\b',
    r'disney', r'pixar', r'marvel', r'\bdc comics\b', r'star wars', r'pok[eé]mon', r'nintendo', r'mickey',
    r'harry potter', r'spider-?man', r'batman', r'superman', r'barbie', r'lego', r'\bnike\b', r'adidas',
    r'coca-?cola', r'pepsi', r'mcdonald', r'starbucks', r'\biphone\b', r'\bapple\b(?! (?:tree|pie|orchard|blossom))',
    r'\bgoogle\b', r'tesla', r'netflix', r'youtube', r'tiktok', r'instagram',
]
NEGATED = re.compile(r'\b(?:no|without|not|never|avoid)\s+(?:\w+\s+){0,2}$', re.I)


def die(msg, code=1):
    print(msg); sys.exit(code)


def load(path):
    try:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        die(f'cannot read {path}: {e}')


def screen(text):
    hits = []
    for pat in SCREEN:
        for m in re.finditer(pat, text or '', re.I if not pat.startswith('in the style of') else 0):
            if NEGATED.search(text[:m.start()][-40:]):
                continue          # "no logos", "without brand names" is what we want
            hits.append(m.group(0))
    return hits


def ref_path(base, ref):
    p = ref.get('path', '')
    return p if os.path.isabs(p) else os.path.join(base, p)


def check(doc, base):
    errs, warns = [], []
    shots = doc.get('shots') or []
    if not doc.get('project'):
        errs.append('no "project" (a short name used in file names)')
    if not (doc.get('ai_label') or '').strip():
        errs.append('no "ai_label": the line that says the footage is AI-generated (the owner can change it, not drop it)')
    if not shots:
        errs.append('no "shots"')
    glob_excl = [x.lower() for x in doc.get('does_not_show') or []]
    for d in DEFAULT_EXCLUSIONS:
        if not any(d.split()[0] in x for x in glob_excl):
            errs.append(f'top-level "does_not_show" lacks the standing exclusion: {d}')
    seen = set()
    for i, s in enumerate(shots):
        sid = s.get('id') or f'#{i + 1}'
        tag = f'shot {sid}'
        if not s.get('id'):
            errs.append(f'{tag}: no "id"')
        elif not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,23}', s['id']):
            errs.append(f'{tag}: id must be lowercase letters, digits and "-", at most 24')
        if sid in seen:
            errs.append(f'{tag}: id used twice')
        seen.add(sid)
        prov, model, mode = s.get('provider'), s.get('model'), s.get('mode', 'text')
        if prov not in PROVIDERS:
            errs.append(f'{tag}: provider must be one of {sorted(PROVIDERS)}')
            continue
        if not model:
            errs.append(f'{tag}: no "model"')
            continue
        prompt = (s.get('prompt') or '').strip()
        if not prompt:
            errs.append(f'{tag}: no "prompt"')
        if not s.get('purpose'):
            warns.append(f'{tag}: no "purpose" (what the shot does in the video)')
        if not s.get('does_not_show'):
            errs.append(f'{tag}: no "does_not_show" (say what this shot must not contain)')
        takes = s.get('takes', 1)
        if not isinstance(takes, int) or not 1 <= takes <= 4:
            errs.append(f'{tag}: "takes" must be 1 to 4 (our working default cap; more takes cost more)')
        sec = s.get('seconds')
        if 'contentModeration' in json.dumps(s.get('extra') or {}):
            errs.append(f'{tag}: "extra" may not change the provider\'s content moderation')
        spec = MODELS.get((prov, model))
        if spec is None:
            warns.append(f'{tag}: model {model!r} is not in this script\'s table: read its fields in the provider\'s API reference before the request is built')
        else:
            if mode not in spec['modes']:
                errs.append(f'{tag}: {model} takes mode {sorted(spec["modes"])}, not {mode!r}')
            if sec not in spec['durations']:
                errs.append(f'{tag}: {model} takes seconds in {sorted(spec["durations"])}, not {sec!r}')
            if prov == 'runway':
                ratios = spec['ratios'].get(mode, set())
                if s.get('ratio') not in ratios:
                    errs.append(f'{tag}: {model} ({mode}) takes ratio in {sorted(ratios)}, not {s.get("ratio")!r}')
            else:
                if s.get('aspect', '16:9') not in spec['aspects']:
                    errs.append(f'{tag}: {model} takes aspect in {sorted(spec["aspects"])}')
                if s.get('resolution', '720p') not in spec['resolutions']:
                    errs.append(f'{tag}: {model} takes resolution in {sorted(spec["resolutions"])}')
            if spec['prompt_max'] and len(prompt.encode('utf-16-le')) // 2 > spec['prompt_max']:
                errs.append(f'{tag}: prompt longer than {spec["prompt_max"]} characters')
            if s.get('negative') and not spec['negative']:
                errs.append(f'{tag}: {model} has no negative prompt field: write the negatives into the prompt ("no text, no people")')
            if 'audio' in s and s['audio'] and not spec['audio']:
                errs.append(f'{tag}: {model} makes no audio')
        refs = s.get('references') or []
        if mode == 'image' and not refs:
            errs.append(f'{tag}: mode "image" needs a reference image with role "first"')
        if mode == 'text' and prov == 'runway' and refs:
            errs.append(f'{tag}: a Runway text shot sends no images; use mode "image"')
        if spec and spec.get('max_refs') and len(refs) > spec['max_refs']:
            errs.append(f'{tag}: at most {spec["max_refs"]} reference images')
        roles = [r.get('role') for r in refs]
        if prov == 'gemini' and refs:
            warns.append(f'{tag}: Gemini: say each image\'s role in the prompt; the role field is not sent')
        if 'last' in roles and 'first' not in roles:
            errs.append(f'{tag}: a "last" frame needs a "first" frame')
        if prov == 'gemini' and 'first' in roles and 'last' in roles and isinstance(sec, int) and sec > 10:
            errs.append(f'{tag}: first and last frame together allow at most 10 seconds')
        for r in refs:
            p = ref_path(base, r)
            rt = f'{tag}: reference {r.get("path")!r}'
            if spec and r.get('role') not in spec['positions']:
                errs.append(f'{rt}: role must be one of {sorted(spec["positions"])}')
            if os.path.splitext(p)[1].lower() not in IMAGE_EXT:
                errs.append(f'{rt}: only JPEG, PNG or WebP images')
            if not os.path.isfile(p):
                errs.append(f'{rt}: file not found')
            elif os.path.getsize(p) > INLINE_MAX:
                errs.append(f'{rt}: {os.path.getsize(p)} bytes; resize it under {INLINE_MAX} bytes (it is sent inline)')
            if not (r.get('owner') and r.get('rights')):
                errs.append(f'{rt}: say who owns it ("owner") and on what terms it may be used ("rights")')
            if r.get('shows_person'):
                errs.append(f'{rt}: shows a person; this agent does not send images of real people to a generator')
        for field in ('prompt', 'on_screen_text'):
            hits = screen(s.get(field) or '')
            if hits:
                errs.append(f'{tag}: {field} screen: {", ".join(sorted(set(hits)))} -- rewrite without real people, likenesses, brands, logos or protected characters')
    return errs, warns


def review(doc, base, out):
    rows = ['| Shot | Seconds | Provider / model | Takes | Purpose | Prompt | References | Does not show |',
            '|---|---|---|---|---|---|---|---|']
    send = {}
    total = 0
    for s in doc.get('shots', []):
        refs = s.get('references') or []
        reft = '; '.join(f'{r.get("path")} ({r.get("role")}, owner: {r.get("owner")})' for r in refs) or 'none'
        prompt = (s.get('prompt') or '').replace('|', '/').replace('\n', ' ')
        if s.get('negative'):
            prompt += f' NEGATIVE: {s["negative"]}'
        rows.append(f'| {s.get("id")} | {s.get("seconds")} | {s.get("provider")} / {s.get("model")} | {s.get("takes", 1)} | '
                    f'{s.get("purpose", "")} | {prompt} | {reft} | {"; ".join(s.get("does_not_show") or [])} |')
        send.setdefault(s.get('provider'), []).append((s.get('id'), len(s.get('prompt') or ''), [r.get('path') for r in refs]))
        total += (s.get('seconds') or 0)
    host = {'runway': 'Runway (api.dev.runwayml.com)', 'gemini': 'Google Gemini API (generativelanguage.googleapis.com)'}
    lines = [f'# Shot list for review: {doc.get("project")}', '',
             f'{len(doc.get("shots", []))} shots, {total} seconds of footage before cutting. '
             'Nothing has been generated and nothing has been sent anywhere yet.', '',
             *rows, '',
             '## What generating sends, and where', '']
    for prov, items in send.items():
        lines.append(f'- **{host.get(prov, prov)}**: the prompt text of shots '
                     + ', '.join(f'{i} ({n} characters)' for i, n, _ in items)
                     + '; reference images: ' + (', '.join(p for _, _, ps in items for p in ps) or 'none') + '.')
    lines += ['',
              'These go to the provider only for the shots you approve, and only after you approve the cost estimate. '
              'The provider\'s own terms and usage policy apply to them and to the output (Runway: Terms of Use and Usage '
              'Policy; Google: Gemini API Additional Terms and Generative AI Prohibited Use Policy); read your plan\'s terms for '
              'what you may do with generated footage. I do not promise commercial rights.', '',
              '## Standing exclusions', '', *[f'- {x}' for x in doc.get('does_not_show') or []], '',
              f'## AI label', '', f'Every shot made here is AI-generated. Proposed label: «{doc.get("ai_label")}». '
              'Where a platform or the law asks for a label, the finished video carries it.', '',
              '## Next step', '', 'If this is right, I will make the cost estimate for your OK on the budget. '
              'Change anything here first and I will check it again.']
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')
    print(f'wrote {out}')


def main(argv):
    if len(argv) < 2 or argv[0] in ('-h', '--help'):
        print(__doc__.strip()); return 0 if argv and argv[0] in ('-h', '--help') else 1
    cmd, path = argv[0], argv[1]
    doc = load(path)
    base = os.path.dirname(os.path.abspath(path))
    errs, warns = check(doc, base)
    for w in warns:
        print('warning:', w)
    for e in errs:
        print('ERROR:', e)
    if cmd == 'check':
        shots = doc.get('shots') or []
        print(f'{len(shots)} shots, {sum(s.get("seconds") or 0 for s in shots)} s, '
              f'{sum(s.get("takes", 1) for s in shots)} takes planned: {"errors" if errs else "ok"}')
        return 3 if errs else 0
    if cmd == 'review':
        if errs:
            print('fix the errors before the owner sees the shot list'); return 3
        if '--out' not in argv:
            die('review needs --out <file.md>')
        out = argv[argv.index('--out') + 1]
        if os.path.abspath(out) == os.path.abspath(path):
            die('refusing to write over the shot list')
        review(doc, base, out)
        return 0
    die(f'unknown command {cmd!r}')


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
