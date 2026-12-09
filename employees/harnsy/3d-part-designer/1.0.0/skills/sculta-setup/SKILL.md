---
name: sculta-setup
description: Set up Sculta 0.4.6 on the owner's machine after the owner's yes - the npm package sculta-3d pinned at exactly 0.4.6 (CLI and the modelling MCP server), the print and CNC add-ons built from the release tag's source with cargo, the three MCP servers wired, and a smoke test that proves each one answers. Use once per machine or project, before the first part, and whenever a check reports a version other than the pin.
---

# Sculta setup

Sculta (open source, GPL-3.0-or-later, by wrong-nebula) is a 3D modelling engine an agent drives with short text scripts. This employee runs it as separate programs on the owner's machine and talks to them through their command lines and MCP servers; nothing of Sculta is copied into this employee.

How far each step is proven: every command and number below was run in our sample setup on Linux x64 (Node 25, Rust 1.99, December 2026). Sculta is a young project that changes daily: if a command answers differently from what is written here, stop and report it instead of guessing.

**Route:** part-brief → **sculta-setup** → part-model → make-check → part-handover.

## What gets installed, and the message before it

Before the first install, tell the owner in plain words what will be fetched, from where and how big, and wait for the yes:

- **From the npm registry:** `sculta-3d` exactly 0.4.6. One package, no dependencies, no install scripts, 1.6 MB: a WebAssembly build of Sculta with the `sculta` command and the `sculta-mcp` server. Needs Node.js 18 or newer.
- **From GitHub, the source of release v0.4.6** (tag commit `48d3a9879a6b`, 7 December 2026), needed for the print and CNC checks, which every part gets: the repository is cloned at that tag and two add-ons are built with cargo. Cargo also fetches about a dozen small Rust libraries from crates.io (serde, serde_json, thiserror, smallvec and their helpers). Needs Rust 1.82 or newer; the build took 21 s and left a 72 MB build folder here.
- **Optional, only for a STEP file that goes to a machine shop:** OpenCascade's Python bindings (pip package `cadquery-ocp==8.0.1.1.0` from PyPI, Apache-2.0, OpenCascade itself LGPL-2.1) in a separate virtual environment for `step-check.py`. 1.3 GB in our sample: ask separately, say the size.

Nothing else is installed. The npm package is Sculta's own prebuilt WebAssembly build, published from commit c2d1aa9 (the v0.4.6 code after the rename to Sculta); the add-ons are built here from tag v0.4.6. No other prebuilt binaries are used.

## Rules

- **Pinned:** `npm install --save-exact sculta-3d@0.4.6`; the add-ons from tag `v0.4.6` only. An upgrade is a separate request: test it on one known part, compare the results, then ask.
- **Install into the project's own folder** (`work/sculta/`), never globally, never with `curl ... | sh`.
- **No keys, no accounts, no network at run time.** Sculta's CLI, MCP servers and add-ons work offline; check that nothing else is configured (no HTTP server mode is started).
- **Blender is not needed.** The `.blend` export calls a local Blender; skip that format unless the owner has Blender and asks for it.
- **The add-ons still carry the project's old name.** At tag v0.4.6 the print and CNC crates are `forma-print` 0.4.2 and `forma-cad` 0.1.0 (the project was renamed from Forma to Sculta right after this release). Their binaries and MCP server names say «forma»; that is expected.

## Steps

1. **Check tools:** `node -v` (18+), `npm -v`; for the add-ons `cargo --version` (Rust 1.82+) and `git --version`. Missing Rust: tell the owner and offer the official rustup installer as their own step; without the add-ons no part is handed over as checked for printing or milling.
2. **Install the package** (after the yes): in `work/sculta/` run `npm init -y` then `npm install --save-exact sculta-3d@0.4.6`. Check: `npx sculta --version` prints `sculta 0.4.6`.
3. **Build the add-ons** (after the yes): `git clone --depth 1 --branch v0.4.6 https://github.com/wrong-nebula/sculta.git work/sculta/src`, check `git -C work/sculta/src rev-parse HEAD` starts with `48d3a9879a6b`, then in `work/sculta/src/`: `cargo build --release --locked -p forma-print -p forma-cad`. Check: `work/sculta/src/target/release/forma-print --version` and `forma-cad --version`.
4. **Wire the MCP servers** in the harness's MCP settings (stdio, no environment, no keys):
   - `sculta`: command `npx`, args `["sculta-mcp"]`, run from `work/sculta/` (or the absolute path of `node_modules/.bin/sculta-mcp`). Tools: `eval`, `inspect`, `tx`, `export`.
   - `sculta-print`: command `<abs>/work/sculta/src/target/release/forma-print`, args `["--mcp"]`. Tools: `print_check`, `print_prep`, `print_export`, `print_profiles`.
   - `sculta-cad`: command `<abs>/work/sculta/src/target/release/forma-cad`, args `["--mcp"]`. Tools: `cad_inspect_step`, `cad_import_step`, `cad_cnc_check`, `cad_iso_fit`, `cad_params`, `cad_probe`.
   The command lines do the same work; when the MCP servers are not wired yet, use the CLI and say so.
5. **Smoke test:** evaluate a 20 mm cube with a 5 mm hole in mm (`units("mm")`, `box(20,20,20) | cut(cyl(2.5, 30))`) with `--strict`, export STL, run `forma-print check` on it and `forma-cad hardware M4`. Expect `WT=ok NM=0`, `g=1`, a PASS or a named warning, and the M4 table line. Write the versions into `checks.md`.

## Known gaps in 0.4.6 (from our run)

- `sculta inspect <file>` is listed in the project's notes but the npm CLI 0.4.6 answers «unknown subcommand»: use `features(part)` in a script or the MCP `inspect` tool.
- `forma-cad` accepts a script only with the old extension `.forma`; a `.sculta` file is refused. Pass the STEP or STL, or a copy of the script named `.forma`.
- Lists cannot be joined with `+` in the language («arithmetic: expected number»): build a profile from simple shapes instead.

## Clean up

When the owner says the project is done: the build folder `work/sculta/src/target` (72 MB) and the optional OpenCascade environment can go; ask first. Never delete the owner's parts.

## Sources

- Sculta 0.4.6 documentation and source (GPL-3.0-or-later, wrong-nebula): facts only - commands, tool names, formats, units, exit codes. No text copied; Sculta runs as separate programs.
- npm registry metadata for `sculta-3d` 0.4.6 (files, engines, no scripts, no dependencies).
- Our own sample setup, December 2026.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence. Sculta is a separate program under its own licence; this employee is not made or endorsed by its authors.
