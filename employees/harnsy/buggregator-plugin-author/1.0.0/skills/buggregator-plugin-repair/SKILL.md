---
name: buggregator-plugin-repair
description: Find out why a Buggregator plugin makes no card or a wrong one, and repair it - read its state and last error, tell a broken plugin from a request nobody took and from a pause, reproduce the fault with plugin_try on the event that failed, change the smallest thing, try the old good requests again, save over the old text only on the owner's yes, and know the way back. Use when a plugin has an error, cards stopped coming, a card shows wrong or empty values, or the owner pastes the sentence «Copy for your AI agent» from the Plugins page.
---

# Repairing a plugin

While a plugin is broken, a request over HTTP stays in the feed as an HTTP dump, so there is time to look first. Two exceptions, to be told to the owner at once: `events` in `GET /api/settings` has no `http-dump`, then such requests are not stored; or the plugin has a port (`listen`), then a message that failed is an event of type `plugin` with the title «could not read a message», the error and the bytes, and while its port is closed nothing is received at all.

What each state and message means is in the Buggregator docs: https://docs.buggregator.dev/plugins/for-agents.md (traps, limits, trying) and https://docs.buggregator.dev/config/plugins.md, section «When a plugin fails». The rules of the skill `buggregator-plugin-write` hold here too.

## 1. Which fault is it?

Call `plugins_list`, then look at the newest request of that path (`http_list`, `http_get`).

| You see | It is | Go to |
|---|---|---|
| `last_error` with a message and an event | the plugin took the request and failed on it | step 2 with that event |
| state `error` | the file does not load, or its port did not open (`listen.open` is `false`, often a port that is taken) | read the message, `plugin_get` for the text; for a port see who holds it and ask before you change the number |
| state `paused` or `stopped` | too slow, too much memory, or a crash: paused from the first time on, longer each time, stopped after the fifth in a row. An ordinary Lua error never pauses. Good requests stay HTTP dumps meanwhile and raise `failed` too | step 2, with the largest request |
| state `off` | somebody turned it off | ask who and why before turning it on |
| an HTTP dump, no plugin error | nobody took it | `plugin_try` with the plugin's name: `why` names the condition that did not hold |
| the same, but `plugin_try` says `taken: true` | the request came before the plugin was saved or while it was off or paused; or the sender named the type itself, and then plugins are never asked | its time first, then its headers and address: `X-Buggregator-Event`, or `http-dump@` before the host. Taking that out is a change to the sender |
| a card from another plugin | two plugins want the same request; the first by name wins | narrow the `takes` of one, ask when it is not yours |
| no request at all | the program did not send it, or it was a `GET` | the sender, not the plugin |
| the plugin is not in the list | the container was recreated without a kept folder | the file in the project, then tell the owner about the folder |
| a card with wrong values | the data changed its form | step 2 with that event |

## 2. Reproduce, then change

1. `plugin_get`: keep the present text as `work/buggregator-plugins/<name>.before.lua`.
2. `plugin_try` with the plugin's name and the event that failed. For a plugin with a port give the bytes of the failed event in `hex` or `text`. You must see the same error. When you cannot reproduce it, say so and do not guess a fix.
3. Find the cause in the data: which field is missing, `null`, of another type, longer than before? Ask whether that is normal for the sender. A field that should always be there and is not may be a fault of the project: the card should show it, not hide it, and the finding goes to the developer.
4. Change the smallest thing that covers the whole kind of fault, not this one event. Do not rewrite a plugin you did not write, and do not wrap everything in `pcall`: it turns an error with a line into a silent card.
5. `plugin_try` with the new text: the event that failed, one that worked before, and the cases of `buggregator-plugin-write` step 5 that touch your change. The good ones must give the same card as before. While the old plugin is on, each bad example you send raises its `failed` count: say so.

## 3. Save on a yes

Repairing means overwriting. Show the difference in a few lines, say what caused it, and wait for the yes; on a shared server name who else sees these cards. Exception: a plugin you made in this same task on the owner's own server. The save needs `overwrite: true`; without it the server answers that the name is taken.

After saving, send the failed kind of request again with invented values and look at the card. State `ok`, `taken` grown, `failed` not grown.

**The way back:** `plugin_get` lists earlier versions; saving the source of one brings it back. The server keeps the last 10 texts, and where `kept` is `false` they go away with the container, so the `.before.lua` file of step 2 is the safe copy. Name the version and the file in the hand-over.

## Hand-over

What was wrong, in one sentence a person who does not know Lua understands. What changed. What it was tried on. Which old requests stay HTTP dumps (they do not turn into cards by themselves). What the project's developer should look at, if the data was at fault.
