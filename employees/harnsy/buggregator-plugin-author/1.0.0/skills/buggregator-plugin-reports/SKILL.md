---
name: buggregator-plugin-reports
description: Show each run of a project's tests and linters as one card in Buggregator 2.24.0 or newer - find the tools the project already uses, turn on the ready plugin reports or eslint, run the tool with a report file, send it, check the card against the tool's own numbers, and leave the owner one command or a small script. Use when the owner wants to see test runs, PHPUnit, pytest, Vitest, Go, Java, PHPStan, ESLint, Ruff or scanner results in Buggregator.
---

# Test and linter runs as cards

One run is one card: how many failed, which, why, how long. Buggregator does not compare runs and keeps no history beyond the cards. It does not replace the tool's own output and never decides whether a build is green.

The commands are in the Buggregator docs, kept up to date there. Open the page you need, do not write them from memory:

- **https://docs.buggregator.dev/plugins/languages.md**: the command for each language and tool.
- https://docs.buggregator.dev/config/test-reports.md: what the card shows, CI, limits, why a card may be missing.
- https://docs.buggregator.dev/plugins/security-scanners.md, https://docs.buggregator.dev/plugins/coverage.md, https://docs.buggregator.dev/plugins/load-test.md: other kinds of reports, each with a plugin text. Ask `plugin_examples` first: newer servers bring more ready plugins, and a ready one is better than a copied text.

The rules, the check of the server and the terms of saving are those of the skill `buggregator-plugin-write`; do its step 1 first.

## Steps

1. **See what the project has.** Read its manifest and scripts (`composer.json`, `package.json`, `pyproject.toml`, `go.mod`, `pom.xml`, `Makefile`, the CI file). Take the tools that are there; do not bring in a new test tool or linter. A tool that needs an extra package to write its report (Jest, RSpec, .NET and others): name the package and wait for a yes.
2. **Is the plugin on?** `plugins_list`. If not: `reports` for tests and most linters, `eslint` for ESLint. Turning one on is a save: say that `reports` also opens port 4010 without a login, reachable wherever the main port is, and that without a kept folder it goes away with the container, then wait for the yes. In Docker the port stays inside unless it was published. Sending over HTTP does not need it.
3. **Run the tool once** the way the project runs it, with the report written to a file under `work/`, and note its own numbers. Tests that need a database or keys: ask how the project runs them. Never point them at production.
4. **Send the file** to the path of the docs page. For `reports` its last part is the project's name. ESLint's JSON goes to exactly `/reports/eslint`: with another last part there is no card.
5. **Check the card against the tool.** The number of tests, failures and skipped must be the same as in the tool's own output. A difference is a finding, not a detail: known ones are on the docs pages (Go counts the parent of a failed subtest too; Maven and Gradle send a card for each class).
6. **See a red one too.** A green card alone does not prove the set-up. When nothing fails, take a copy of the report in `work/`, change one test into a failure there, send it as `<name>-example` (ESLint: to `/reports/eslint` again, with an invented file name such as `example.js` in the report), and say that this card is an example. Do not break the owner's tests for it.
7. **Leave one command.** Show the diff for a script in the project's own place (`composer` or `npm` script, `Makefile`), get the yes, run it from there once more. The exit code must stay that of the tests: keep the status, send the report with a short time limit, ignore a failed send, exit with the status. Buggregator being off must change nothing.

CI is a change for the whole team: propose it, and leave the edit to the DevOps engineer or to the owner's yes.

## When there is no card

Over HTTP the report is then an HTTP dump, as long as `events` in `GET /api/settings` has `http-dump`; without it nothing is stored. The table «No card?» of the test reports page names the reasons. A report with secrets in its messages (a connection string in a stack trace) lands on the card as it is: tell the owner, and offer to change the plugin's text so that it cuts them.

## Hand-over

The command to run, what the card shows, the tool's numbers beside the card's, what was installed or changed, whether the plugin is kept, and which cards are examples.
