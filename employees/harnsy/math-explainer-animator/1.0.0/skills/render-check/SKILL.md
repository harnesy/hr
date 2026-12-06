---
name: render-check
description: Set up a Manim Community project and render it with checks: uv project, LaTeX (TinyTeX with the documented package list by default), health check, a low-quality smoke render, a still of every scene, the final render at the agreed quality, a poster frame, and a check of size, frame rate and length. Use before the first scene is run on a machine, and for every render that is shown to the owner.
---

# Render check

Renders are cheap at low quality and slow at high quality. This skill sets the project up once, renders small first, looks at stills, and makes the final render only when layout and timing are stable.

**Route:** request → explainer-plan → math-check (plan) → **render-check (setup)** → manim-scene → voice-sync (if voiced) → math-check (code and stills) → **render-check (final)** → hand-over.
Before this skill: an approved plan (setup), or written scenes (renders). After it: `manim-scene` (setup) or the hand-over (final).

## When to use

- First run on a machine or in a new project.
- Every render shown to the owner: a draft, a still for review, the final file.

## Inputs

- The agreed quality and frame: 1080p at 60 fps by default; 720p, 1440p or 4K, or a vertical frame, on request.
- The scene file and class names from `manim-scene`.
- The owner's yes for every install below.

## Setup (once per machine or project, each install after the owner's yes)

1. **List what will be installed and from where, and ask.** Python 3.11 or newer, the `uv` tool, the `manim` package and its wheels from PyPI; on Linux, to build ManimPango and pycairo from source (PyPI carries no Linux wheels for their current releases, so check first with `pkg-config --exists cairo pangocairo`), a C compiler, Python headers, `pkg-config` and the Cairo and Pango development packages from the system package manager (on Debian-based systems `build-essential python3-dev libcairo2-dev libpango1.0-dev`); on macOS `cairo` and `pkg-config` through Homebrew; LaTeX (step 3). The owner installs system packages, or says you may. If they cannot be installed, the official image `manimcommunity/manim:v0.22.1` (about 2 GB, with Cairo, Pango, LaTeX and FFmpeg inside) renders the same scene files with Docker, after the owner's yes to pulling it; mount a folder that Docker is allowed to share.
2. **Project.** `uv init --bare <project>`, then in it `uv add "manim==0.22.1"` (the release these skills were checked on; another only on the owner's word). Run Manim as `uv run manim …` so the project's environment is used. Manim Community renders video through its own Python packages; it needs no separate FFmpeg program to render (Manim Voiceover's recorder does need FFmpeg; see voice-sync; so does joining scene files, Renders step 4).
3. **LaTeX**, needed only for `MathTex` and `Tex`. Default: TinyTeX, a small TeX distribution, installed with its own installer (show the installer and where it comes from before it runs: on Linux and macOS the script at `https://yihui.org/tinytex/install-bin-unix.sh`, which installs into `~/.TinyTeX` and links its programs into `~/.local/bin` unless `TINYTEX_DIR` names another folder; with the list below it takes about 500 MB on disk), then the packages Manim needs, with the TeX Live package manager `tlmgr install`:
   `amsmath babel-english cbfonts-fd cm-super count1to ctex doublestroke dvisvgm everysel fontspec frcursive fundus-calligra gnu-freefont jknapltx latex-bin mathastext microtype multitoc physics preview prelim2e ragged2e relsize rsfs setspace standalone tipa wasy wasysym xcolor xetex xkeyval`
   A full TeX Live (`sudo apt install texlive-full` on Debian-based systems, `texlive-scheme-full` with dnf), MacTeX on macOS or MiKTeX on Windows only on the owner's word; say that a full distribution is large.
4. **Health check.** `uv run manim checkhealth`: it checks that `manim` is on the path and is Manim Community, and that `latex` and `dvisvgm` are found. At the end it asks whether to render and preview a test scene; answer no and do your own smoke render instead.
5. **First line of any Manim output** reads `Manim Community <version>`; if it does not, the wrong Manim is installed.

## Renders

1. **Smoke render at low quality** (854x480, 15 fps): `uv run manim -ql <file>.py <Scene>` (for a vertical frame, a draft with `pixel_width = 540`, `pixel_height = 960` in `manim.cfg`). Output: `media/videos/<file>/480p15/<Scene>.mp4`. Add `-a` to render every scene in the file.
2. **A still of every scene**: `uv run manim -s -ql <file>.py <Scene>` writes the last frame to `media/images/<file>/<Scene>_ManimCE_v<version>.png`. For a moment inside a scene, take a frame from the rendered file (`ffmpeg -ss <t> -i <file>.mp4 -frames:v 1 <still>.png`, or PyAV), and look at frames in the middle of each scene, not only its last frame: overlaps often appear only while things move. Look at each still as an image: formulas whole and sharp, nothing cut off at the edges, labels not covering curves, text large enough for the screen it will be watched on, enough contrast with the background. Fix, then re-render the still.
3. **Frame and quality.** Presets: `-ql` 854x480 15 fps, `-qm` 1280x720 30 fps, `-qh` 1920x1080 60 fps (the default when no flag is given), `-qp` 2560x1440 60 fps, `-qk` 3840x2160 60 fps. Vertical: in a `manim.cfg` file in the same folder as the scene file, under `[CLI]`, set `pixel_width = 1080`, `pixel_height = 1920`, `frame_rate = 30` and `frame_width = 4.5`, and render without a `-q` flag (a `-q` preset or `-r` changes only the pixel size, not the frame's width in scene units). The frame stays 8 units high and becomes 4.5 units wide, so check the layout on a still first. `--transparent` (`-t`) for an overlay gives a MOV file, never an MP4.
4. **Final render** only after the stills and the smoke render are right and `math-check` has passed the code: `uv run manim -qh <file>.py <Scene>` (or the agreed preset; no `-q` flag for a vertical frame set in `manim.cfg`), output under `media/videos/<file>/1080p60/`. `-o <name>` names the file for a single scene; `--save_sections` adds one file per section under `sections/`. One class per plan scene gives one file per scene: join them in plan order with FFmpeg's concat demuxer and stream copy (`ffmpeg -f concat -safe 0 -i list.txt -c copy <name>.mp4`), or render one class with sections. With Manim Voiceover add `--disable_caching` (see `voice-sync`).
5. **Poster frame**: a still at the final quality (`-s -qh`) of the scene that carries the key idea; check that it still reads when shrunk to thumbnail size.
6. **Check the files** you hand over: width, height, frame rate and length match what was agreed, the length matches the plan or the narration, and every scene is present in order. Read them from the file, for example with the PyAV package that comes with Manim (`uv run python -c "import av,sys; c=av.open(sys.argv[1]); v=c.streams.video[0]; print(v.width, v.height, v.average_rate, c.duration/1e6)" <file>.mp4`), or with `ffprobe` if it is installed.
7. **Clean the cache** for a scene when renders look stale: `uv run manim cache clear <file>.py <Scene>`.

## Rules

- No install without the owner's yes; nothing piped from the network into a shell before the owner has seen it.
- Low quality until layout and timing are stable; the final quality once.
- Sizes, lengths and render times are reported after the render, never promised before.
- Default output is a 16:9 MP4 and a poster frame; other formats (`--format=webm`, `--format=gif`, `--format=png-sequence`) only when asked.

## Do not promise

- How long a high-quality render will take, or how large the file will be, before it is made.
- That the video plays on a given platform; formats for platforms belong to the finisher.

## Artefacts

- The final MP4 (or MOV), the poster PNG, the stills used for review, the render commands as run, and a short note with resolution, frame rate, length and size of each file.
- A list of what was used and its licence: Manim Community (MIT), Manim Voiceover (MIT) if used, the LaTeX distribution, fonts, and the voice (see `voice-sync`).

## Hand-over

- **To the owner:** the files, the note and the licence list. Nothing is published or uploaded by this skill.
- **To the video editor or finisher**, when the video needs cuts, burned-in captions, loudness work or platform formats: the master render, the section files if any, the subtitle file and the narration audio.

How far this is proven: commands, presets and paths come from the Manim Community documentation and code at commit 637c86f (release v0.22.1). We have not run the install on every system; say so when a step fails.

## Sources

Built on the Manim Community documentation (docs.manim.community, source in github.com/ManimCommunity/manim at commit 637c86f; © 2020–2026 The Manim Community Dev Team, MIT licence): installing with uv, optional LaTeX and the minimal package list, the installation FAQ, output and configuration, adapted; quality presets and frame sizes from the Manim Community code (MIT; © 2018 3Blue1Brown LLC, © 2024 the Manim Community Developers), facts only. Built on the «manim-video» skill of ECC (github.com/affaan-m/ECC, commit 4adeee6; affaan-m, MIT licence): smoke render first, raise quality when stable, one poster frame that reads small, adapted.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence. No scripts are carried with this skill.
