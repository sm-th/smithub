# smithub

An audit of what you did in each work session, built from [ActivityWatch](https://activitywatch.net) data.

For every session smithub lists what came out of it — things shipped, actions done, work left in progress,
things dropped, questions explored — each with the facts behind it: problems, what was tried and how it
went, how it works, whose decisions were made, what is still open. Unfinished work shows up as open loops
next to the finished, so nothing you started is forgotten.

## How it works

1. **Atoms.** One atom is one continuous focus on one window, tab or place inside an app. Window events are
   cut to the time you were present (keyboard or mouse input, plus dictation or calls if you record them).
2. **Sessions.** Presence with no break longer than `session_break_minutes` is one session.
3. **Tasks.** One model call groups a session's atoms into tasks and projects, from what each atom says
   about itself: time, app, window title, page, and what you dictated. No screen text at this step.
4. **Task descriptions.** One model call per task writes what was done, from the task's atoms in full:
   dictations verbatim and the screen text, if you record it. A task longer than `llm.max_prompt_chars`
   is described in parts, one call each, and one more call merges them.
5. **Audit.** One model call per project lists everything done in the session, each with a status:
   `shipped`, `done`, `in progress`, `dropped` or `explored`.

Sessions are processed independently; nothing is carried from one to the next.

## Data it reads

| Source | Required | What it gives |
| --- | --- | --- |
| `aw-watcher-window` | yes | app, title and (for browsers that report it) URL of the focused window |
| `aw-watcher-afk` | yes | when you were at the keyboard |
| a dictation watcher | no | your own words: decisions and requirements, the strongest signal |
| a screen text watcher | no | what was on screen, so the descriptions can say what was actually done |
| other presence buckets | no | time that counts as present without input, such as calls |

Optional sources are named in the config. A dictation event carries the text in `data.text`. A screen text
event is one captured frame, with the event's timestamp as the capture time:

```json
{"app": "Terminal", "window": {"w": 1512, "h": 945},
 "lines": [{"t": "recognised text", "x": 12, "y": 40, "w": 300, "h": 16}]}
```

`app` must be the same name the window watcher reports, and coordinates are in points inside the window.
Frames are stitched per atom: sidebars and other interface chrome are dropped, scrolling and repeated renders
are merged into one document per screen region.

## Limits

- Developed and tested on macOS. Linux should work (standard library only) but is untested; Windows is not
  supported. The default `system_apps` are macOS processes; on other systems set your own.
- The screen text stitching uses fixed distances in points (rows within 4 pt are one row, gutters at least
  12 pt wide, and so on, in `smithub/screen.py`). They were set on macOS text at usual sizes; very large or
  small UI scaling may merge or split rows differently.
- The data must come from one machine; with several, set `hostname`.

## Privacy

Everything stays on your machine except the model calls. What goes to the model: window titles, URLs (without
query and fragment), dictations and screen text. Before that, [gitleaks](https://github.com/gitleaks/gitleaks)
scans all of it, and every secret it finds is replaced with `[secret]` in everything sent;
the prompts also tell the model not to reproduce passwords, codes, tokens or card numbers. If gitleaks cannot
run, smithub stops instead of sending unscanned text. Use a model provider you trust with this data, or a
local model through any OpenAI-compatible server.

Outputs and the model answer cache go to `out_dir`. They describe your work in detail; keep them private.

## Install

Python 3.9 or newer, standard library only. gitleaks must be installed for the secret scan.

```sh
pip install .
```

or run it from the source folder with `python3 -m smithub`. With Nix: `nix run github:sm-th/smithub -- --help`.

## Configure

Copy `config.example.json` to `~/.config/smithub/config.json` and edit it. smithub reads the first of:
`--config <file>`, `$SMITHUB_CONFIG`, `./config.json`, `~/.config/smithub/config.json`. Keys you leave out
keep the defaults from `smithub/config.py`, which documents every key.

The keys you will most likely set:

- `sources`: bucket names without the `_<hostname>` suffix.
- `hostname`: which machine to read when the data comes from several.
- `places`: for apps whose title carries a stable id of a place inside them (a terminal pane, a chat), a
  regex with a group named `id`. Without it every new title is a new atom. For a terminal titled
  `host > workspace > #a1b2c3 > task`:
  `{"app": "MyTerminal", "pattern": "(?:^| > )(?P<id>#[0-9a-f]{6})(?: > |$)"}`.
- `title_rewrites`: regex replacements for parts of a title that flicker without meaning a new focus.
- `app_hints`: lines added to the prompts about your tools, such as what your terminal's title means.
- `output_language`: the language the model writes in.
- `llm`: `backend` is `omp` (the default: the [omp](https://github.com/can1357/oh-my-pi) command line, with
  `openai-codex/gpt-6.2-sol`, the model smithub was tested with) or `openai` (any OpenAI-compatible
  `/chat/completions` API: OpenAI, OpenRouter, a local server, a proxy). The API key is read from the file
  `api_key_file`, or else from the environment variable named in `api_key_env`, and sent as `Bearer <key>` in
  `api_key_header` (`Authorization` unless a proxy wants another header). `thinking` is sent as `--thinking`
  to omp or `reasoning_effort` to the API, or `null` to leave it out.
- `on_session`: a command to run for every newly processed session, such as a script that mails the digest.

## Use

```sh
smithub atoms --file export.json.gz           # one line per atom; full text in out/atoms-<day>.md
smithub atoms --day 2030-01-07 --show 12 13   # two atoms in full, read from the running ActivityWatch
smithub sessions --file export.json.gz        # the audit of every session in the data
smithub sessions --day 2030-01-07 --model openai-codex/gpt-6.2-sol
smithub sessions --finished                   # sessions that have ended since the last run; for a timer
```

`--file` takes an ActivityWatch export (`.json` or `.json.gz`); `--day` and `--finished` read the server at
`activitywatch_url`.

### On a timer

Run `smithub sessions --finished` every minute or so (cron, a systemd timer, launchd). Each run reads
ActivityWatch from where the last processed session ended (the first run reads `first_lookback_hours` back
and skips a session that was already going then) and processes the sessions that are over: no presence for
`session_break_minutes`. A run that starts while another is still working exits at once. After a run fails
(no model configured, a model error, the network), the next runs wait 1, 2, 4… minutes, at most
`retry_max_minutes`, instead of redoing the work every minute; the wait and the last error are in
`out_dir/retry-<model>.json`, and deleting it retries at once.

For this to run by itself, with a Mac pushing its ActivityWatch data into a NixOS VM every minute,
see [Run smithub in a Lima VM](docs/vm.md).

With `on_session` set, each newly processed session's digest is written to `out_dir/digests-<model>/` and the
command is run with its path as the last argument:

```json
"on_session": "/usr/local/bin/mail-digest --to me@example.com"
```

If the command fails, the session stays in `pending-<model>.json` and is handed over again on the next run,
in order. A session the command accepted is not handed over again, unless smithub is killed right between
the command's success and saving that.

## Output

In `out_dir`, two streams per model, oldest first, kept across runs; processing a session again replaces
only its records:

- `sessions-<model>.jsonl` and `.md`: per session, everything done with its status and facts, then its tasks;
- `tasks-<model>.jsonl` and `.md`: every task with its full description, to go deeper.

Each item in the audit points to the ids of the tasks it came from.

## Tests

```sh
python3 -m unittest discover -s tests -t .
```

## Website

The English site is static. Publish only `site/public`, never the repository root or a session export.
The example report uses fictional data. No Python installation or site build is required.

- **Cloudflare Workers Builds:** use the repository root, leave the build command empty and keep
  `npx wrangler deploy`. `wrangler.jsonc` points to the static files and enables the custom 404 page.
- **Cloudflare Pages (Git integration):** set the root directory to `site`, the build command to
  `exit 0` and the output directory to `public`. Pages handles deployment without a Wrangler command.

## License

[Apache-2.0](LICENSE)
