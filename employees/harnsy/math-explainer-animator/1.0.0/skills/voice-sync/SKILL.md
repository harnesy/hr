---
name: voice-sync
description: Time Manim animations to narration inside the scene with Manim Voiceover: run times from each line's length, bookmarks on words, subtitles from the narration text; the owner's recorded voice or an offline engine by default, a cloud speech service only with the owner's yes. Use when an explainer has a voice, or a narration line changed.
---

# Voice sync

In a narrated explainer the voice sets the pace. Manim Voiceover, a plugin for Manim Community, puts each narration line inside the scene: the animation under a line lasts as long as the line takes to say, and a bookmark starts an animation on a chosen word. No separate timing file and no video editor are needed to line picture and voice up.

**Route:** request → explainer-plan → math-check (plan) → render-check (setup) → manim-scene → **voice-sync** → math-check (code and stills) → render-check (final) → hand-over.
Before this skill: scene classes from `manim-scene` and the narration notes in `scenes.md`. After it: `math-check` compares the narration text with its log; `render-check` makes the final render.

## When to use

- The explainer has a voice.
- A narration line changed: re-time the scenes it touches.

## Inputs

- The narration lines, written from the plan's narration notes: plain spoken sentences, numbers written as they are said, nothing the math-check log has not passed. The owner approves the text before it is voiced.
- The owner's choice of voice (below) and, for a cloud service, the owner's yes and, where it needs one, the owner's own key.

## Choosing the voice (in this order)

1. **The owner's own recorded voice** with `RecorderService`: the owner runs the render in a terminal at a microphone and reads each line when asked. You cannot record a voice; you prepare the scene and the command. Needs PyAudio, PortAudio, and the FFmpeg program for saving the recording (system packages: the owner's yes).
2. **An offline engine on this machine**, `PyTTSX3Service`, for drafts and timing: no text leaves the machine and no key is needed. Its own documentation rates the quality as poor, it needs `espeak` on Linux (a system package: the owner's yes) and does not work reliably on macOS. Good enough to time a draft; the owner then records over it or picks another voice.
3. **A cloud service, only after the owner's yes**: `GTTSService` (gTTS: no key, but every line goes to Google's translation service), `GeminiService` (a Gemini API key or Google Cloud credentials), `AzureService` (an Azure account). Before the first line is sent, tell the owner which service it is, that the narration text will be sent there, and whose key is used; wait for the yes. The key is the owner's: it stays in the environment or in the `.env` file the plugin reads, and you never write, print, log or commit it.

Never make a voice that imitates a real person.

## Steps

1. **Install after the owner's yes**, only the extras needed: `uv add "manim-voiceover[recorder]"` or `"manim-voiceover[pyttsx3]"` (or `gtts`, `gemini`, `azure` for a cloud service the owner approved). The plugin can offer to install missing packages on the fly and asks for permission; do not answer that prompt yourself, install explicitly instead.
2. **Make the scene a voiceover scene**: inherit from `VoiceoverScene` (with `MovingCameraScene` too when the camera moves: `class S(MovingCameraScene, VoiceoverScene)`), and set the service at the top of `construct` with `self.set_speech_service(...)`.
3. **Wrap each line**: `with self.voiceover(text="...") as tracker:` and inside it the animations for that line, with `run_time=tracker.duration` for one animation that spans the line. If the animations end early, the scene waits for the line to finish.
4. **Bookmarks for words**: put `<bookmark mark='A'/>` before a word in the text; inside the block, `self.wait_until_bookmark("A")` waits for that word, `tracker.time_until_bookmark("B")` gives the seconds until the next one, and `tracker.get_remaining_duration()` the rest of the line. Bookmarks in the owner's recording need word timings from speech recognition (the `transcribe` extra, which installs OpenAI Whisper): ask before adding it.
5. **Draft, then the final voice**: time everything with the offline engine (or an approved cloud voice); when the owner is happy, switch the service to `RecorderService` for the owner's recording, or keep the approved voice.
6. **Render with `--disable_caching`**, as the plugin's documentation asks: `uv run manim -ql --disable_caching <file>.py <Scene>`, then the final quality through `render-check`.
7. **Subtitles**: the line text becomes the subtitle by default (`subcaption=` gives a different one); Manim writes an `.srt` file next to the video. Check it against the approved text.
8. **Measure**: the length of each scene and of the whole video from the rendered file (`render-check`); compare with the plan. Too long means shorter lines, never a sped-up voice.

## Rules

- Text leaves this machine only with the owner's yes, and only to the service the owner approved.
- Every hand-over note says which voice made the narration: the owner's recording, an offline engine, or a named cloud service.
- The narration says nothing the screen and the math-check log do not support.
- One narration procedure: this one, inside the scene. A finished narrated master that needs mixing, loudness work, burned-in captions or platform versions goes to the video editor or finisher.

## Do not promise

- A voice quality you cannot hear. You measure lengths and read the subtitle file; the owner listens once before anything goes out.
- Languages: other languages depend on the service the owner picks; a test line first.

## Artefacts

- The scene file with the voiceover blocks, the approved narration text, the `.srt` subtitle file, the voiced audio the plugin keeps in the media folder, and a note: voice, service, where the text went.

## Hand-over

- **To `render-check`:** the scenes for the final render with `--disable_caching`.
- **To the video editor or finisher**, for a narrated master that needs finishing: the render, the subtitle file and the narration audio, with the voice note.

How far this is proven: the API names and install extras come from the Manim Voiceover documentation and code at commit 3dc0d95 (PyPI 0.4.0) and the Manim Community «Adding voiceovers» guide. We have not recorded with every service on every system.

## Sources

Built on Manim Voiceover's README, installation page, quickstart, speech-services page and bookmark example (github.com/ManimCommunity/manim-voiceover, commit 3dc0d95; © 2022 the Manim Community Developers, MIT licence), adapted. Built on the Manim Community documentation «Adding Voiceovers to Videos» (docs.manim.community, commit 637c86f; © 2020–2026 The Manim Community Dev Team, MIT licence), adapted. Subtitle file location from the Manim Community code (MIT), facts only.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence. No scripts are carried with this skill.
