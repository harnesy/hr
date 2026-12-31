---
name: buggregator-setup
description: Install and start a local Buggregator server with the owner's OK - install script, single binary (with an optional signature check since Buggregator 2.11.0) or Docker, every port and what listens on it, binding to 127.0.0.1, in-memory or persistent storage and retention (since 2.11.0), projects, the version check and the update from the UI (since 2.11.0), sign-on with an allow-list (since 2.14.0), the host names and page origins a browser may use (since 2.22.0), the OpenTelemetry ports, the size limit and the proxy's lasting certificate (since 2.23.0), agent access that is on by default, Lua plugins and the container's user (since 2.24.0), and the connection note. Use before any other Buggregator skill, and when the owner asks how to run it.
---

# Buggregator setup

Buggregator is a free, self-hosted debugging server for local development. One program takes in what an app sends while it runs: Sentry errors, Ray and VarDumper dumps, Monolog logs, mail sent over SMTP, Inspector traces, XHProf profiles, HTTP requests and SMS. It shows them in a web UI and offers them to an AI agent over MCP (on by default since 2.24.0; before, only when the owner turns it on). It is built for a developer's own machine, not for production.

Two facts shape this skill. First, the program listens on every network interface unless told otherwise, and its HTTP proxy on port 8080 is on by default and decrypts HTTPS: on a laptop in a café or a shared server, anyone who can reach the ports can read or add events, use the proxy and, since 2.24.0, connect an agent that deletes events or saves plugins. So every start here pins each address to `127.0.0.1`. Second, its default database lives in memory: a restart wipes every event, which is often what a developer wants and sometimes a surprise.

Status, in one line for the owner: «Runs on your machine under your account; I start it only with your OK and keep every port on 127.0.0.1.»

How far each step is proven: commands and defaults here come from the Buggregator docs and the server code at release v2.14.0, with the install route, Docker tag and upgrade steps checked again at v2.24.0 (sources at the end). On 2026-12-24 we started 2.23.0 in Docker and saw `OTLP_GRPC_ADDR=off` and `OTLP_HTTP_ADDR=off` work, and the proxy certificate on disk. On 2026-12-31 we started 2.24.0 in Docker and saw its ports, `/healthz`, the user 10001, `/mcp` with its switches, a plugin with its port, and plugins that stay on a mounted folder. We have not run every other command ourselves; say so when a step matters and has failed once.

**Addresses.** Buggregator speaks plain HTTP on this machine, without TLS. This skill writes its local addresses without the scheme, as `127.0.0.1:8000/...`; curl accepts them so. Where a setting or a client needs a full URL (a DSN, `INSPECTOR_URL`, `PROFILER_ENDPOINT`, a proxy URL, an MCP client entry), put `http` and `://` in front of the address shown.

**Route:** the owner's OK → pick the install script, the binary or Docker → pin addresses → pick storage → start → version check → connection note → hand on to buggregator-app-connect or buggregator-mcp.

## When to use

- A job needs Buggregator and it is not running yet, or runs with addresses nobody checked.
- The owner asks how to install, start, keep data across restarts, or split events by project.
- Not for wiring the app's SDKs (buggregator-app-connect) or the agent link (buggregator-mcp).

## Inputs

- The owner's OK to install and start it on this machine (rule 1 below), with: binary or Docker; in-memory or persistent; which ports are free.
- The project folder of the app being debugged, if any, as an absolute path.
- Whether the app runs on the host or in Docker containers: it decides which host name the app uses (`127.0.0.1` or the container name).

## Rules

1. **The owner's OK, each time.** Downloading the binary, pulling an image, starting or stopping the server, changing its settings, and deleting its data all change the owner's machine. Ask before each, and say what will happen.
2. **Loopback only.** Every address is `127.0.0.1:<port>`; with Docker every `-p` is `127.0.0.1:<host>:<container>`. Never `0.0.0.0` and never a bare `-p 8000:8000`, even when an example online shows one.
3. **A pinned version.** Download a named release or use a version tag of the image, record it, and never update it unasked, by the UI button either (since 2.11.0, step 5). `latest` is fine only when the owner says so; record what `GET /api/version` reports.
4. **No production data.** Point only development and test apps at it. If the owner wants to aim a staging or production app at it, stop and hand that decision back: real users' data would land in a tool with no login by default.
5. **No secrets in files you write.** SSO client secrets, JWT secrets and the MCP token are the owner's: they set them in their own environment; you never print, store or repeat them.

## Ports

| Port | What listens | Setting (env) | Default bind |
|---|---|---|---|
| 8000 | Web UI, REST API, WebSocket, HTTP intake for Sentry, Ray, Inspector, XHProf, HTTP dumps, SMS, and since 2.24.0 MCP at `/mcp` | `HTTP_ADDR` (flag `-http-addr`) | all interfaces |
| 1025 | SMTP server that catches mail | `SMTP_ADDR` (flag `-smtp-addr`) | all interfaces |
| 9912 | Symfony VarDumper server (not on Windows) | `VAR_DUMPER_ADDR` (flag `-vardumper-addr`) | all interfaces |
| 9913 | Monolog socket handler, JSON lines | `MONOLOG_ADDR` (flag `-monolog-addr`) | all interfaces |
| 8080 | HTTP forward proxy that records traffic and decrypts HTTPS; on by default, can be turned off since 2.24.0 | `PROXY_ADDR` (flag `--proxy-addr` since 2.24.0) | all interfaces |
| 4317 | OpenTelemetry over gRPC, without TLS; on by default since 2.23.0 | `OTLP_GRPC_ADDR` (flag `-otlp-grpc-addr`), `off` = no port | all interfaces |
| 4318 | OpenTelemetry over HTTP; on by default since 2.23.0 (port 8000 takes the same) | `OTLP_HTTP_ADDR` (flag `-otlp-http-addr`), `off` = no port | all interfaces |
| 8001 | MCP on a port of its own, only with `MCP_ENABLED=true` and `MCP_TRANSPORT=http`; not needed since 2.24.0 | `MCP_ADDR` | all interfaces |
| a plugin's port | what that plugin reads, for example 4010 for `reports` (since 2.24.0, only while such a plugin is on) | named in the plugin file | the interface of `HTTP_ADDR` |

A module the owner does not need can be switched off (`CLIENT_SUPPORTED_EVENTS=sentry,smtp,...` keeps only the listed ones; YAML `modules.<name>: false`); its TCP port then stays closed. Module names: `sentry`, `ray`, `var-dump`, `inspector`, `monolog`, `smtp`, `sms`, `http-dump`, `profiler`, and since 2.8.0 `xdebug-trace` (uploaded Xdebug function traces, on by default; buggregator-xdebug) and since 2.23.0 `genai` (calls to language models, on by default; buggregator-app-connect). A `CLIENT_SUPPORTED_EVENTS` list written before 2.23.0 leaves `genai` out until it is added; without `sentry` in it, 4317 and 4318 are off too. Before 2.24.0 the proxy on 8080 cannot be switched off: pin it to loopback. Since 2.24.0 `modules.proxy: false` in the YAML closes it, which suits an owner who does not use it; and with a `CLIENT_SUPPORTED_EVENTS` list it runs only when the list names `proxy`, `http-dump` or `genai`. Plugins stay on whatever that list says; their own switch is below («Plugins»). Only the traffic of your own apps goes through the recording proxy: it decrypts HTTPS, and recording other people's traffic can be unlawful.

The Xdebug proxy (ports 9003 in, 9004 to the IDE) is in buggregator-xdebug; it is in Buggregator since 2.6.0 and off by default.

## Steps

1. **Ask.** Say what you plan: install script, binary or Docker, the version, the ports, in-memory or a data folder. Say that from 2.8.0 Buggregator asks GitHub for a newer release (below) and ask whether to turn that off. Say that from 2.24.0 agents can connect at `/mcp` with no further switch, and ask which of the four fits: as it is, `MCP_READ_ONLY=true` (agents only look), a token, or `MCP_ENABLED=false` (buggregator-mcp). Wait for the yes.
2. **Check the ports are free.** `ss -ltn | grep -E ':(8000|1025|9912|9913|8080|4317|4318)\b'` (macOS: `lsof -nP -iTCP -sTCP:LISTEN`). A port in use: pick another for that setting and tell the owner, or stop the other program only on the owner's word. 4317 and 4318 are often held by an OpenTelemetry Collector or Jaeger: the binary then starts without that port and logs `optional server is off: it could not start`, while `docker run` fails on a published port that is taken. Move the port or set it to `off`.
3. **Install, route A: the install script** (since Buggregator 2.6.0). Use the copy of the script at the release tag, never the one on master: Linux and macOS `https://raw.githubusercontent.com/buggregator/server/v2.24.0/scripts/install.sh`, Windows the `install.ps1` next to it. Save it, show it to the owner, and run it only on the owner's yes:

   ```
   curl -fsSL -o install.sh https://raw.githubusercontent.com/buggregator/server/v2.24.0/scripts/install.sh
   # show install.sh to the owner; on their yes:
   BUGGREGATOR_VERSION=v2.24.0 sh ./install.sh
   ```

   On Windows: save `install.ps1` with `Invoke-WebRequest <script URL> -OutFile install.ps1`, show it, then on the yes set `$env:BUGGREGATOR_VERSION="v2.24.0"` and run `.\install.ps1`. Never pipe a script straight into a shell. The Linux and macOS script puts the binary in `~/.local/bin` without sudo (if that folder is not on `PATH`, run `~/.local/bin/buggregator`); the Windows one in `%LOCALAPPDATA%\Programs\buggregator`, which is not added to `PATH`, so run it by its full path. Both pick the file for this system and CPU and compare it with the release's `checksums.txt` and print «Checksum OK»: that shows the file arrived intact, not who made it. Since 2.11.1 the script also checks the release signature, `checksums.txt.sig`, with OpenSSL 3, and stops when the signature is missing. Without OpenSSL 3 (a stock macOS has LibreSSL, which cannot do it) it checks only the SHA-256; the by-hand check in route B needs OpenSSL 3 as well, so then say that the signature was not checked, and offer to install OpenSSL 3 with the owner's OK. Settings: `BUGGREGATOR_VERSION` (a tag such as `v2.24.0`), `BUGGREGATOR_INSTALL_DIR` (another folder). Never set `BUGGREGATOR_NO_VERIFY=1` (it skips the checksum) or `BUGGREGATOR_NO_SIGNATURE=1` (it skips the signature check), and never set `BUGGREGATOR_BASE_URL` (it points the download elsewhere). The docs also have a one-pass page for agents that installs and starts in one go; this skill still asks first. Then start the binary as in route B.
4. **Start, route B: the binary.** Files on the releases page are named `buggregator-linux-amd64`, `buggregator-linux-arm64`, `buggregator-darwin-amd64`, `buggregator-darwin-arm64`, `buggregator-windows-amd64.exe`, and since 2.6.0 `buggregator-windows-arm64.exe`; each release lists their checksums in `checksums.txt`. Download the asset of the agreed release from `https://github.com/buggregator/server/releases`, check it with `sha256sum` against `checksums.txt` (intact, not who made it), `chmod +x`, and start it with pinned addresses. A file saved from a browser may be blocked once: on macOS (the binary is not notarized by Apple) the owner clears it with `xattr -d com.apple.quarantine buggregator`; on Windows SmartScreen asks, or `Unblock-File .\buggregator.exe`. Clearing that mark is the owner's step.

   **Signature, an optional check by hand** (since 2.11.0): each release also has `checksums.txt.sig`, an ed25519 signature of `checksums.txt`. Before the first start, with the owner, download both next to the binary and check them with OpenSSL 3:

   ```
   (printf '\x30\x2a\x30\x05\x06\x03\x2b\x65\x70\x03\x21\x00'; echo 'bFthyZgjx8k7TUu4ZekM3sa0zSxSRzOTaX2BfxaUH2I=' | base64 -d) > pub.der
   openssl pkey -pubin -inform DER -in pub.der -out pub.pem
   openssl pkeyutl -verify -pubin -inkey pub.pem -rawin -in checksums.txt -sigfile checksums.txt.sig
   sha256sum -c checksums.txt --ignore-missing
   ```

   Success prints `Signature Verified Successfully`, then `sha256sum` checks the binary against the signed list. The public key (raw ed25519, base64) is copied from the server source at the tag, `internal/selfupdate/verify.go`; the owner may compare it there. We ran the signature step on releases v2.11.0 and v2.11.1 with OpenSSL 3.5.5 (2026-11-17); the `sha256sum` step we have not run. A pass shows the list was signed with the key in Buggregator's own source, and the binary matches that list. The docs describe the same check: https://docs.buggregator.dev/install.html#verify-a-download.

   Start:

   ```
   HTTP_ADDR=127.0.0.1:8000 SMTP_ADDR=127.0.0.1:1025 \
   VAR_DUMPER_ADDR=127.0.0.1:9912 MONOLOG_ADDR=127.0.0.1:9913 \
   PROXY_ADDR=127.0.0.1:8080 \
   OTLP_GRPC_ADDR=127.0.0.1:4317 OTLP_HTTP_ADDR=127.0.0.1:4318 ./buggregator
   ```

   The last two exist since 2.23.0 (their flags stop an older server from starting; leave them out there). When no app sends OpenTelemetry, offer `OTLP_GRPC_ADDR=off OTLP_HTTP_ADDR=off` instead.

   Settings can also live in `buggregator.yaml` (or `.yml`) in the working folder, or a file named with `-config <path>`; a file may use `${VAR}` and `${VAR:default}`. Order of strength: flag, then env, then file, then default. A broken file only warns and the defaults apply, so check the addresses after the start. Since 2.6.0 the start stops when a port is taken, and the log names it with `address already in use`; 4317 and 4318 are the exception (step 2).
5. **Start, route C: Docker.** Image `ghcr.io/buggregator/server` (tags such as `2.24.0`, `2.24`, `2` and `latest`; use the exact one):

   ```
   docker run --rm --name buggregator \
     -p 127.0.0.1:8000:8000 -p 127.0.0.1:1025:1025 \
     -p 127.0.0.1:9912:9912 -p 127.0.0.1:9913:9913 \
     -p 127.0.0.1:4317:4317 -p 127.0.0.1:4318:4318 \
     ghcr.io/buggregator/server:2.24.0
   ```

   Leave the 4317 and 4318 line out when no app on this machine sends OpenTelemetry there.

   The image declares 8000, 1025, 9912 and 9913, since 2.23.0 also 4317 and 4318, since 2.24.0 also 8080; a declared port is not open on this machine until you publish it. Publish 8080 only when the job needs the proxy, on `127.0.0.1` too. MCP needs no port of its own since 2.24.0. The port of a plugin (4010 for `reports`) must be published at this start: Docker cannot add one to a running container.
   **Plugins** (since 2.24.0): without a volume they go away with the container. When the owner uses them, add `-v ./plugins:/plugins -e PLUGINS_DIR=/plugins`; with the database on a `/data` volume they are kept next to it already.
   **The container's user** (since 2.24.0): the server runs as uid 10001, not root. It starts as root only to give that user its data files, so volumes of older images keep working. With `--cap-drop ALL`, or to have no root at all, add `--user 10001`; a volume that belongs to root then needs one `chown -R 10001`, the owner's step. `BUGGREGATOR_USER=0` goes back to root: do not suggest it unless something fails without it, and then only on the owner's yes. With a database file in the container's root folder (`DATABASE_DSN=data.db`) the server stays root and logs so: use `/data`.
   **More on Docker:** In Compose, other services reach it as `buggregator:<port>` (a browser in another container that opens the UI by that name needs `ALLOWED_HOSTS=buggregator` since 2.22.0, see «Browser access»); the host ports stay on `127.0.0.1`. A config file goes in with `-v ./buggregator.yaml:/buggregator.yaml`.
   **Memory** (since 2.7.0): with a memory limit on the container (or a systemd `MemoryMax`), Buggregator sets Go's soft memory limit to 90% of the smallest limit it finds and logs `go memory limit`; `GOMEMLIMIT` (for example `400MiB`) overrides it, `GOMEMLIMIT=off` turns it off. With no limit anywhere there is none, and the in-memory database grows with the events.
   **New-version check** (since 2.8.0): at start and every 12 hours Buggregator sends one request to `api.github.com` for the newest server release; the request carries the server version, and GitHub sees the machine's IP address. **Settings → About** (since 2.11.0 **About & updates**, since 2.24.0 **Updates**) then shows when a newer release is out, and `GET /api/settings` has it in the `update` field. Since 2.11.0 that page also has «Check now» (at most once a minute). Say so before the first start and let the owner decide: `UPDATE_CHECK_ENABLED=false` (YAML `update_check.enabled: false`) makes no such call at all, and suits a machine without internet or one that must not call out. `UPDATE_CHECK_INTERVAL` changes how often (at least `1h`). A failed check never stops the start. A newer release shown there is news, not an order: updating stays the owner's decision (rule 3).
   **Update from the UI** (since 2.11.0): nothing installs until someone clicks «Update to <version>» on that page (or calls `POST /api/update`); then Buggregator downloads the release, checks it, replaces the binary, restarts, and rolls back if the new binary does not start. Setting `update.self_update` (env `UPDATE_SELF`, flag `--update-self`), default `auto`: the button appears only for a binary install whose folder is writable and whose HTTP port is loopback-only or behind sign-on; Docker, Kubernetes and an open port without sign-on get commands to copy instead. `on` shows it on an open port without sign-on too; `off` never. `update_check.enabled: false` (`UPDATE_CHECK_ENABLED=false`) turns the button off too. The download comes only from github.com release assets (redirected to GitHub's asset CDN); `UPDATE_RELEASE_URL` (YAML `update.release_url`) points it at a mirror. Under rule 3: never click the button or call `POST /api/update` without the owner's yes for that version, and record `GET /api/version` before and after. Where the owner wants the version held, suggest `UPDATE_SELF=off`; never `on` on an open port. On 2.11.0 only, on a loopback port with no sign-on, `POST /api/update` needs no login: other websites are refused, but a page from another local dev server open in the same browser (for example `localhost:5173`) can start an update to the newest signed release, and with the default in-memory storage the events are then lost on the restart. `UPDATE_SELF=off`, sign-on, or a `CORS_ORIGINS` list that leaves that page's origin out closes this. Since 2.11.1 the update calls accept only the Buggregator UI itself, so another page cannot start them; prefer 2.11.1 or later.
6. **Storage.** Default: SQLite in memory and attachments in memory, all gone on restart. To keep data, with the owner's OK: for the binary `-db ./buggregator.db` (the file is made on the first start); in general `DATABASE_DSN=/data/buggregator.db`, `STORAGE_MODE=filesystem`, `STORAGE_PATH=/data/storage`, and a folder the owner names (Docker: a volume on `/data`). Tell the owner that retention is off by default: a kept database grows until someone clears it or turns retention on.
   **Retention** (since 2.11.0), off by default. `RETENTION_MAX_AGE` (flag `--retention-max-age`, YAML `retention.max_age`): a Go duration such as `30m`, `24h` or `72h`, or whole days such as `7d`; empty, `0` or a bad value keeps everything (a bad value only logs a warning). `RETENTION_MAX_EVENTS` (`--retention-max-events`, `retention.max_events`): a whole number for all projects together, the newest kept; `0` means no cap. Since 2.23.0 also `RETENTION_MAX_SIZE_MB` (`--retention-max-size-mb`, `retention.max_size_mb`), for example `512`: over that size of database and attachments the oldest events, logs, metrics and traces go first, down to 90% of it; `0` means no limit. Pinned events (the UI of 2.23.0 calls them favorites) stay but count towards the size, so when they alone are over the limit every other event is deleted. A database file made without this option is rebuilt once when it is over the limit: that needs free disk space for a copy and pauses intake meanwhile, so say so first. It runs at the start and every minute. Deleting an event deletes its attachments and module data; with a max age it also deletes Sentry logs, metrics and loose spans, and since 2.12.0 OpenTelemetry spans and logs; the event cap counts only event cards and leaves Sentry logs, metrics and traces (OpenTelemetry included) alone; Monolog logs are cards and count. Events pinned in the UI are never deleted, and the age and event caps do not count them. Turning it on, or lowering a value, deletes data at once and for good: the owner's OK first, with the values they pick. Only the newest 20 Xdebug traces are kept either way (since 2.8.0).
7. **Projects (optional).** Project `default` always exists. More projects are listed in YAML: `projects: [{key: shop, name: Shop}]`; since 2.10.0 they exist from the first start (before, with the in-memory database, a listed project showed up only with its first event). An unknown key also appears when its first event arrives, with one exception: a Sentry DSN public key never makes a project, and an unknown one goes to `default`. So a project meant to be picked by a Sentry key is listed here first. There is no REST call to create one. How each SDK names its project is in buggregator-app-connect. With more than one project, the UI of 2.22.0 starts on «All projects»: each card names its project, and Clear in that view deletes the events of every project, so it needs the owner's word for all of them.
8. **Check.** `curl -s 127.0.0.1:8000/api/version` returns `{"version":"..."}`; open `127.0.0.1:8000` once. Since 2.13.0 the UI can show a desktop notification for each new Sentry error (**Settings › Notifications**; only when the UI is opened over https or on localhost); it is the owner's choice in their browser. Since 2.11.0 `buggregator --version` prints the version of the binary and exits. Since 2.24.0 `GET /healthz` answers 200 while the server can store events and 503 when it cannot, with no login, and `docker ps` shows `healthy`; before, there is no health endpoint. Then confirm each port listens on `127.0.0.1` only: `ss -ltn | grep -E ':(8000|1025|9912|9913|8080|4317|4318)\b'` must show `127.0.0.1:`, never `0.0.0.0:` or `*:`. Since 2.11.0 `GET /api/settings` also lists the listeners that are on, in `ports` (for example `{"http":8000,"smtp":1025,"var_dumper":9912,"monolog":9913,"proxy":8080}`, and since 2.23.0 `otlp_grpc` and `otlp_http`): use it beside `ss`, which shows the address each one is bound to. Since 2.24.0 its `mcp` field says how `/mcp` stands: `state` (`on`, `off` or `token_required`), `auth` and `read_only`. Plugin ports are not in `ports`: read them in `GET /api/plugins`. The UI menu shows only the modules the server has enabled.
9. **Write the connection note** (Artefacts).

## Browser access (since 2.22.0)

Two settings decide which web pages may use the UI, its API (`/api/`), the live WebSocket and `/auth/`. SDKs, `curl` and other programs that are not browsers are not affected. Both are server settings: the owner's OK, then a restart.

- **Host names: `ALLOWED_HOSTS`** (comma list; YAML `server.allowed_hosts`). An IP address, `localhost`, names ending in `.localhost` and `host.docker.internal` need nothing. Any other name the UI is opened by, such as `buggregator.test` or the domain of a reverse proxy, must be listed: `ALLOWED_HOSTS=buggregator.test`. Otherwise the page opens but stays empty, and the API answers 403 with `host_not_allowed`. The hosts of origins named in `CORS_ORIGINS` count as listed. `*` turns the check off: do not suggest it, list the names.
- **Pages of other sites: `CORS_ORIGINS`** (YAML `server.cors_origins`). The default `*` now lets any page send events, and nothing more. The API answers pages of the UI itself, pages on `localhost` or `127.0.0.1` while Buggregator is opened on one of them, and origins listed by name; any other page gets 403 with `cross_origin`. For a page elsewhere that calls the API, add its origin and keep the `*` for the SDKs: `*,` followed by the full origin with its scheme, for example that of `tools.example.com`. A page at a listed origin can read and delete events, so list only the owner's own.
- **Behind a reverse proxy**, keep the `Host` header the browser sent. A proxy that sends its own (for example `buggregator:8000`) needs both: that name in `ALLOWED_HOSTS` and the public origin in `CORS_ORIGINS`.
- **Before 2.22.0** the default `*` also let pages of other sites call the API. That is a reason to offer the update.

## The proxy's certificate (kept since 2.23.0)

The proxy on 8080 signs HTTPS answers with a certificate authority (CA) of its own. Before 2.23.0 it was new at every start; since 2.23.0 it is kept on disk, so an app trusts it once.

- **Where**: `proxy-ca` next to the database file, or with the in-memory database `buggregator/proxy-ca` in the user's config folder (Linux: `~/.config/`). `PROXY_CA_DIR` (YAML `proxy_ca_dir`, flag `--proxy-ca-dir`) names another folder; `PROXY_CA_DIR=memory` writes nothing and makes a new one at every start. In Docker without a volume it goes with the container.
- **The folder holds a private key** (`proxy-ca.pem`). Whoever has it can read the HTTPS traffic of anything that trusts this CA. Never copy, print, commit or share it.
- **Trusting it is the owner's step.** `buggregator proxy trust` saves the public certificate to `buggregator-proxy-ca.crt` and prints how to trust it; it changes nothing itself. Without the binary: `curl -o buggregator-proxy-ca.crt 127.0.0.1:8000/api/proxy/ca.crt`. Propose trust in one development app on the developer's own machine, on their yes (buggregator-app-connect), never run the printed system-wide commands yourself, and advise against them.
- **When the job is done**, offer to take the trust back out of the app and to delete the certificate file.

## Plugins (since 2.24.0)

A plugin is one small Lua file that turns JSON or XML no built-in module knows, such as a webhook of another service, into a readable card. You turn plugins on and off and keep them safe. Writing one for the owner's own data is not your job: it goes to a Buggregator plugin author, when hr.harnsy.dev or the owner's team has one; else say so and give the owner the guide https://docs.buggregator.dev/plugins/for-agents.html.

- **On by default.** `PLUGINS_ENABLED=false` (YAML `plugins.enabled: false`) turns them all off; `MCP_PLUGIN_WRITE=false` (YAML `mcp.plugin_write: false`) keeps agents from saving or switching them, while the page still can. Nothing changes until a plugin is saved.
- **Ready ones inside the server**: ask the server which it has, with `GET /api/plugin-examples` or the MCP tool `plugin_examples`; later releases may bring more. In 2.24.0: `reports` and `eslint` (test and linter runs, buggregator-e2e), `stripe`, `grafana`, `github-actions`, and with a port of their own `syslog` (5140), `redis` (6390), `redis-answers` (6391) and `smpp` (2775). Turn one on, on the owner's yes, with **Turn on** on the page **Plugins**, or:

  ```
  curl -s 127.0.0.1:8000/api/plugins -H 'Content-Type: application/json' -d '{"example":"reports"}'
  ```

  It works from the next request, for everybody who uses this server. `409` means the name is taken; nothing changed.
- **Off again**: the page, `POST /api/plugins/<name>/off`, or the MCP tool `plugin_switch`. The file stays and its port closes; requests it took are ordinary HTTP dumps again. `DELETE /api/plugins/<name>` deletes it: the owner's word.
- **Keeping them**: plain files in one folder, next to the database file, else in the user's config folder (Linux: `~/.config/buggregator/plugins`); `PLUGINS_DIR` (YAML `plugins.dir`) names another. In Docker without a volume they survive `docker restart`, not a new container; started with `--rm`, as in step 5, `docker stop` already removes the container and them. `GET /api/plugins` names the folder in `dir` and says `kept: false` when they would be lost: read it before saving one, and tell the owner. A folder mounted read-only (`:ro`) works, and nobody can save or switch there.
- **A plugin can open a TCP port**, without a login, also with sign-on: `reports` opens 4010. It listens where `HTTP_ADDR` does, so on loopback when that is pinned. In Docker publish it on `127.0.0.1` only, or leave it unpublished when it is not used. Name the port before the yes, and check `listen` in `GET /api/plugins`.
- **What a plugin cannot do**: read files, use the network or start programs. When it fails, the request is kept as an HTTP dump with `plugin_error`; nothing is lost while the module `http-dump` is on. A `CLIENT_SUPPORTED_EVENTS` list without it drops the requests that no plugin took or that a plugin failed on, and the sender still gets 200.
- A plugin text from outside is code for the owner's server: show it before it is saved.

## Login for the UI (only on the owner's word)

The UI and API are open to anyone who reaches port 8000. On a shared host the owner may turn on single sign-on: `AUTH_ENABLED=true`, `AUTH_PROVIDER` (`auth0`, `google`, `github`, `keycloak`, `gitlab` or `oidc`), `AUTH_PROVIDER_URL`, `AUTH_CLIENT_ID`, `AUTH_CLIENT_SECRET`, `AUTH_CALLBACK_URL` (path `/auth/sso/callback`), `AUTH_JWT_SECRET` (required, else the start fails). The owner enters the secrets. Know its limits: intake, the TCP ports, plugin ports and the proxy never ask for a login. MCP does not know the sign-on either: since 2.24.0 `/mcp` stays closed with it (403, `mcp_token_required`) until `MCP_AUTH_TOKEN` is set, one token for all agents; the socket and the port 8001 of an older setup stay open. Since 2.6.0 the module APIs (Sentry, profiler, SMTP, mocks) and the live feed need the session token when SSO is on; on older builds they answered without one. SSO does not make a server safe to open to the internet; loopback does.

**Who may sign in** (since 2.14.0). Without a list, every account the provider signs in gets in, and the start logs `auth: no allowed_emails/allowed_domains set: every account the provider signs in gets access`. When sign-on is on and the server is reachable from other machines, agree the list with the owner and set it: `AUTH_ALLOWED_EMAILS` and `AUTH_ALLOWED_DOMAINS` (comma lists; YAML `auth.allowed_emails`, `auth.allowed_domains`). An account gets in when its email is on the first list or its domain on the second; the provider must confirm the email, and for `google` the domain is the Workspace domain. Microsoft Entra ID needs the optional claim `xms_edov`, or everyone is refused. The list is checked on every token use, so adding one signs out sessions that do not match; a refused user sees «Access denied». `AUTH_ADMIN_EMAILS` (YAML `auth.admin_emails`) names who may read the audit log (`GET /api/audit`, kept 90 days); left empty, every signed-in user may read it. The log holds each user’s email and IP address: when people other than the owner sign in, suggest naming its readers in `AUTH_ADMIN_EMAILS`.

**After the upgrade to 2.14.0** everyone signs in once more: tokens from older versions are refused (`token session is closed`). Users and sessions live in the database, so with the default in-memory storage each restart signs everyone out. A sign-in link is valid for 10 minutes; an old one shows «Sign-in expired»: start the sign-in again.

**Helm** (chart 3.3.0 or newer, `oci://ghcr.io/buggregator/helm-chart/buggregator`; chart 3.13.0 runs server 2.24.0): the same lists are `auth.allowedEmails`, `auth.allowedDomains`, `auth.adminEmails`. With GitHub as the provider, set `auth.scopes` yourself: the chart's default `openid,email,profile` is not what the server uses for GitHub (`read:user,user:email`). Since chart 3.11.0 the Ingress hosts are passed to `ALLOWED_HOSTS` by the chart; other names go into `allowedHosts`. Do not set `ALLOWED_HOSTS` in `extraEnv` there: it replaces the Ingress hosts. Only a chart of 3.10.0 or older with a 2.22.0 image needs it in `extraEnv`. Chart 3.12.0 also opens 4317 and 4318 on its Service; `otlp.grpc=false` and `otlp.http=false` turn them off. Since chart 3.13.0 `mcp.enabled` left unset means MCP is on at `/mcp`, also through the Ingress: agree `false`, or `mcp.authToken`, before the update. The chart has no setting for a plugin's port.

## Stopping and going back

- Stop: Ctrl+C on the binary, or `docker stop buggregator`, only on the owner's word. With in-memory storage, say first that the events will be gone, and with a `--rm` container also the saved plugins when `kept` in `GET /api/plugins` is `false`.
- Wrong settings: stop, fix the env or file, start again, repeat step 8.
- Remove: delete the binary or the image and any data folder only on the owner's word.
- Upgrade (rule 3, the owner's yes for that version): the first start of 2.14.0 runs 4 database migrations, and the feed filters index older events in the background, so filters may miss old events for a while. With sign-on, everyone signs in once more. From 2.14.0 to 2.21.0 four more migrations run by themselves at the first start (2.16.0, 2.17.0, 2.19.0, 2.20.0); with 2.21.0 the trace list's `status` means the whole trace and the root's own status moves to `root_status`, so tell the owner when a script of theirs reads it. To 2.22.0: before the update, ask by which name the UI is opened and whether a page elsewhere calls the API, and set `ALLOWED_HOSTS` and `CORS_ORIGINS` first («Browser access»). One migration runs by itself and puts the thrown exception first in stored Sentry chains; chained errors received before stay in their old groups, and new ones form a new group. To 2.23.0, say and ask before the update:
  - Two more ports open, 4317 and 4318: pin them to `127.0.0.1` or set them to `off` in the start command; an old command of the binary does neither. In Docker an old command does not publish them on this machine; to use them add `-p 127.0.0.1:4317:4317 -p 127.0.0.1:4318:4318`, and leave the two address settings alone there.
  - `verify_ssl` now counts for each webhook on its own. A webhook with `verify_ssl: true` and a self-signed certificate was delivered while another one had the check off (`false`, or no `verify_ssl` line: the default is no check); now it fails. Look through `webhooks` in `buggregator.yaml` with the owner; `verify_ssl: false` on that one webhook, only for an address of the owner's own, keeps it working.
  - The `url` label of the webhook metrics holds only scheme and host. Dashboards and alerts that filter by the full URL need a change; those are the owner's.
  - Each webhook has a queue of 1024 events; when it is full, new events are dropped for that webhook and counted in `buggregator_webhooks_dropped_total`.
  - A database file is updated at the first start and profiles whose events are long deleted go: the release notes give about 1 second for 25 MB and 10 seconds for 590 MB. No way back to the older version is documented, so copy the database file first, with the server stopped.
  - The proxy's CA is written to disk (above).
- Upgrade to 2.24.0 (from 2.23.0 this includes the patch 2.23.1), say and ask before the update:
  - **Agents can connect at `/mcp` of port 8000 as soon as it starts**, on a shared server too, and may do what the page can. Agree one of the four from step 1 first. `MCP_ENABLED=false` now wins over the config file; before, a file with `mcp.enabled: true` won. Older connections over the socket or port 8001 keep working. Port 8001 now checks the `Host` header: opened by a domain name of the owner's own, that name goes into `ALLOWED_HOSTS`.
  - **Plugins are on** («Plugins»): agree `PLUGINS_ENABLED=false` or `MCP_PLUGIN_WRITE=false` where the owner wants neither.
  - **The image runs as uid 10001** (step 5): volumes of older images keep working; a start with `--cap-drop ALL` works, but without `--user 10001` it stays root.
  - **The proxy may close**: with a `CLIENT_SUPPORTED_EVENTS` list that names none of `proxy`, `http-dump`, `genai`, nothing listens on 8080 any more. Add `proxy` to keep it.
  - **Webhooks** (since 2.23.1): an answer of 4xx, 301, 302 or 303 is a failed delivery; before, the event was lost and counted as delivered. After a redirect put the new address in `url`; the log names its scheme and host. In `buggregator_webhooks_sent_total` these move to `success="false"`, so an alert of the owner's may start to fire. 408, 425 and 429 are tried again like 5xx.
  - **Scripts of the owner's**: `DELETE /api/event/{uuid}` answers 404 in 2.24.0 for an event that is already gone (before: 200). Build no check on that code: a script takes both as «gone». A broken `subject_regex` in the mail API is a 400 (before: it matched nothing).
  - **The first start takes longer on a big file**: the release notes give about 9 seconds for 2 GB, then up to 6 minutes of indexing in the background while the server works. The notes describe no way back: copy the database file first, with the server stopped.

## Do not promise

- A login on intake, the SMTP port, the proxy or a plugin's port: none exists; MCP has at most one shared token.
- `/mcp` on port 8000, plugins, `/healthz` or a switch for the proxy on a build before 2.24.0.
- Plugins that outlive a Docker container without a volume.
- Events kept after a restart with the default storage.
- A size cap or automatic cleanup by default: retention is off until the owner turns it on (since 2.11.0, step 6); only the newest 20 Xdebug traces are kept in any case (since 2.8.0).
- That the install script checked the signature where OpenSSL 3 is missing (it falls back to the checksum), or on 2.11.0 and earlier (since 2.11.1).
- That a port is local because an example said so: check with `ss`.
- That sign-on keeps strangers out without an allow-list: since 2.14.0 set `AUTH_ALLOWED_EMAILS` or `AUTH_ALLOWED_DOMAINS`; before 2.14.0 there is none.
- The install script on a build before 2.6.0: it came with that release.
- The UI by a domain name on 2.22.0 or later without that name in `ALLOWED_HOSTS`, or the API to a page of another site under `CORS_ORIGINS=*`.
- The OpenTelemetry ports, `RETENTION_MAX_SIZE_MB` or a lasting proxy certificate on a build before 2.23.0.
- That Buggregator never calls out: since 2.8.0 it asks GitHub for new releases unless the check is off.

## Artefacts

- The connection note, five to ten lines: system; install route; binary path and release, or image and tag; `GET /api/version` answer; each address as `ss` shows it, and since 2.11.0 the `ports` of `GET /api/settings`; storage (memory, or the DSN and folder) and retention (off, or its values); modules switched off; projects; MCP on or off; update check on or off, and since 2.11.0 the `UPDATE_SELF` value; sign-on on or off, and since 2.14.0 whether an allow-list is set; since 2.22.0 `ALLOWED_HOSTS` and `CORS_ORIGINS` when set; since 2.23.0 ports 4317 and 4318 (address or off), the folder of the proxy's CA, and each app that trusts it; since 2.24.0 the `mcp` state of `GET /api/settings`, the plugins that are on, their folder with `kept`, and their ports; who said yes to the start, and when; the date.

## Hand-over

- Next: buggregator-app-connect to point the app at it; buggregator-mcp to give an agent read access.
- A host that must be reachable by other people or machines: to the owner and their DevOps engineer, with the facts above; you do not open ports beyond loopback.

## Sources

This skill is made by harnsy, not an official Buggregator product; no endorsement by the Buggregator project is implied.

Facts only: commands, settings and short technical phrases as written; no passages taken: the Buggregator documentation at https://github.com/buggregator/docs (commit 345fdfc, the head on 2026-11-11; pages getting-started, install, agent-setup, config/server, config/projects, config/sso, config/http-proxy), which carries no licence, and the published pages https://docs.buggregator.dev/install.html#verify-a-download (read 2026-11-17), https://docs.buggregator.dev/config/sso.html, https://docs.buggregator.dev/config/helm-chart.html and https://docs.buggregator.dev/config/server.html (read 2026-11-23); the Buggregator server releases v2.11.0, v2.11.1, v2.12.0, v2.13.0 and v2.14.0 (release notes https://github.com/buggregator/server/releases/tag/v2.11.0, https://github.com/buggregator/server/releases/tag/v2.11.1, https://github.com/buggregator/server/releases/tag/v2.12.0, https://github.com/buggregator/server/releases/tag/v2.13.0 and https://github.com/buggregator/server/releases/tag/v2.14.0, source https://github.com/buggregator/server/tree/v2.14.0, the signing key in internal/selfupdate/verify.go; MIT, with a LICENSE file since v2.9.0), read 2026-11-23. The install scripts gained the signature check in release v2.11.1; they and the signing key were read again in v2.14.0, unchanged (scripts/install.sh, scripts/install.ps1), and compared again from v2.14.0 to v2.21.0, unchanged. The release notes v2.15.0 to v2.21.0 (https://github.com/buggregator/server/releases, upgrade sections), the image tag 2.21.0 and the published page https://docs.buggregator.dev/config/helm-chart.html (chart 3.10.0), read 2026-12-10. For 2.22.0: the release notes https://github.com/buggregator/server/releases/tag/v2.22.0, its source https://github.com/buggregator/server/tree/v2.22.0 (install scripts and signing key unchanged since v2.21.0), the interface release https://github.com/buggregator/frontend/releases/tag/1.49.0, the published pages https://docs.buggregator.dev/config/server.html#browser-access, https://docs.buggregator.dev/guides/reverse-proxy.html and https://docs.buggregator.dev/config/helm-chart.html (chart 3.11.0), and the image tag 2.22.0, read 2026-12-22. For 2.23.0: the release notes https://github.com/buggregator/server/releases/tag/v2.23.0, its source https://github.com/buggregator/server/tree/v2.23.0 (signing key unchanged since v2.22.0; the install scripts changed only in the start hint they print), the interface release https://github.com/buggregator/frontend/releases/tag/1.50.0, the docs at commit 0473c4b (pages config/server, config/opentelemetry, config/http-proxy, config/webhooks, config/metrics, config/helm-chart with chart 3.12.0, getting-started), and the image tag 2.23.0, read and started 2026-12-24. For 2.24.0: the release notes https://github.com/buggregator/server/releases/tag/v2.23.1 and https://github.com/buggregator/server/releases/tag/v2.24.0, the source https://github.com/buggregator/server/tree/v2.24.0 (install scripts and signing key unchanged since v2.23.0), the docs at commit ae5d481 (pages config/server, config/mcp, config/plugins, config/plugin-ports, config/http-proxy, config/database, config/helm-chart with chart 3.13.0, security), and the image tag 2.24.0, read and started 2026-12-31. On webhook answers the docs at commit ae5d481 say that a 4xx counts as delivered; this skill follows the release notes and the source, where it is a failure. The docs and the code agree that every port listens on all interfaces by default.

Text © 2026 Pavel Buchnev (harnsy). Licensed under CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). The names «harnsy» and «hr.harnsy.dev» are not covered by this licence.
