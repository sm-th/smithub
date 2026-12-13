"""Settings: defaults here, overridden by a JSON file the user keeps outside the code.

The file is looked up in this order: the --config argument, $SMITHUB_CONFIG,
./config.json, ~/.config/smithub/config.json. Keys missing from it keep their defaults;
nested objects ("sources", "llm") are merged key by key.
"""

import json
import os
from pathlib import Path

DEFAULTS = {
    # Where ActivityWatch runs, for reading a day straight from the server.
    "activitywatch_url": "http://localhost:5600/api/0",
    # The machine to read when the data holds several ("_<hostname>" in bucket names); null when
    # there is only one.
    "hostname": None,
    # Bucket names without the "_<hostname>" suffix. Only "window" and "afk" are required;
    # the others may be null when you do not record them.
    "sources": {
        "window": "aw-watcher-window",
        "afk": "aw-watcher-afk",
        # Events whose time counts as presence even without keyboard or mouse input,
        # for example dictation or calls.
        "presence": [],
        # Dictation: events with the dictated text in data.text.
        "dictation": None,
        # Screen text: one event per captured frame, the event timestamp being the capture time,
        # with data.app (as the window watcher names it), data.window {w, h} and data.lines
        # [{t, x, y, w, h}] in points inside the window.
        "screen": None,
    },
    # How to recognise one place inside an app whose title carries a stable id, e.g. a
    # terminal pane. Each rule: {"app": name, "pattern": regex with a group "id"}. Text after
    # the matched id is what the window is about.
    "places": [],
    # Rewrites applied to titles before atoms are joined, for parts that flicker without
    # meaning a new focus: [{"app": name or null, "pattern": regex, "replace": text}].
    "title_rewrites": [],
    # Apps that are system prompts, never real focus.
    "system_apps": ["loginwindow", "CoreServicesUIAgent", "universalAccessAuthWarn", "Control Center"],
    # Window managers: their untitled windows are overlays, titled ones (settings) are real focus.
    "window_managers": [],
    # Atoms shorter than this are left out of lists and sessions, unless something was dictated.
    "min_atom_seconds": 10,
    "keep_atoms_with_dictation": True,
    # A hole up to this long between events of the same window still counts as one atom.
    "join_gap_seconds": 30,
    # Atoms shorter than this are marked as possible misses (landing on the wrong window).
    "miss_seconds": 2,
    # A break in presence longer than this ends a work session.
    "session_break_minutes": 15,
    # Lines added to the model prompts about the tools you use, e.g. what a terminal title means.
    "app_hints": [],
    # Language the model writes in.
    "output_language": "English",
    "llm": {
        # "omp": the omp command line (https://github.com/can1357/oh-my-pi), which reaches the
        # model through your own login; "openai": any OpenAI-compatible chat completions API.
        # The default is the setup smithub was tested with.
        "backend": "omp",
        "base_url": "https://api.openai.com/v1",
        # The API key: read from api_key_file when set, else from the variable api_key_env.
        "api_key_env": "OPENAI_API_KEY",
        "api_key_file": None,
        # Header that carries "Bearer <key>"; a proxy may want another one than Authorization.
        "api_key_header": "Authorization",
        "group_model": "openai-codex/gpt-6.2-sol",
        "describe_model": "openai-codex/gpt-6.2-sol",
        # Passed as reasoning_effort to the API, or as --thinking to omp; null to omit.
        "thinking": "medium",
        "parallel_calls": 4,
        "max_prompt_chars": 400000,
        "timeout_seconds": 1800,
    },
    # Command that runs gitleaks; secrets it finds are cut out before anything reaches a model.
    # Set "secret_scan" to false only if nothing you capture can hold secrets.
    "secret_scan": True,
    "gitleaks": "gitleaks",
    "out_dir": "out",
    # `sessions --finished` on its first run reads this many hours back; later runs start where
    # the last processed session ended.
    "first_lookback_hours": 24,
    # After a failed `sessions --finished` run, the next ones wait 1, 2, 4… minutes, at most this.
    "retry_max_minutes": 60,
    # Command run for every newly processed session, with the path of that session's Markdown
    # digest as its last argument, e.g. to mail it. A failed run is retried on the next run.
    "on_session": None,
}


def merged(base, override):
    out = dict(base)
    for key, value in override.items():
        out[key] = merged(base[key], value) if isinstance(value, dict) and isinstance(base.get(key), dict) else value
    return out


def find(explicit=None):
    """The config file to read, or None for defaults only. A file named by --config or
    $SMITHUB_CONFIG must exist: falling back could send data to a different model provider."""
    chosen = explicit or os.environ.get("SMITHUB_CONFIG")
    if chosen:
        path = Path(chosen).expanduser()
        if not path.is_file():
            raise SystemExit(f"config file not found: {chosen}")
        return path
    for candidate in (Path("config.json"), Path.home() / ".config" / "smithub" / "config.json"):
        if candidate.is_file():
            return candidate
    return None


def load(explicit=None):
    """Defaults merged with the config file, if any; the file's path is in "_path"."""
    path = find(explicit)
    user = json.loads(path.read_text(encoding="utf-8")) if path else {}
    config = merged(DEFAULTS, user)
    config["_path"] = str(path) if path else None
    config["out_dir"] = str(Path(config["out_dir"]).expanduser())
    return config
