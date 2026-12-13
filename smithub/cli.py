"""Command line: `smithub atoms` lists what had focus, `smithub sessions` writes the audit."""

import argparse
import fcntl
import json
import shlex
import subprocess
import sys
import time as time_
from collections import Counter
from datetime import date, datetime, time, timedelta
from pathlib import Path

from . import atoms as A
from . import config as C
from . import events as E
from .redact import cutter, secrets_in
from .screen import atom_documents, chrome_texts
from .sessions import Pipeline, deliver, empty_session, last_end, sessions, write_streams


def log(*parts):
    print(*parts, file=sys.stderr, flush=True)



class NoFocus(SystemExit):
    """The data has no window focus while the person was present."""


class Day:
    """Atoms of one export with what the person said and saw in each; with until, only the
    presence that ended by then."""

    def __init__(self, config, export, until=None):
        sources = config["sources"]
        events = E.by_source(export, sources["window"], config["hostname"])
        for need in ("window", "afk"):
            if sources[need] not in events:
                raise SystemExit(f"no {sources[need]} bucket in the data; set sources.{need} in the config")
        self.present = [p for p in E.presence(events, sources) if until is None or p[1] <= until]
        self.atoms = A.build_atoms(E.clip(events[sources["window"]], self.present), config)
        if not self.atoms:
            raise NoFocus("no window focus while present in the data")
        frames = A.frames_by_atom(self.atoms, events.get(sources["screen"], []) if sources["screen"] else [])
        self.frames = frames
        self.stats = Counter()
        self.docs = atom_documents(self.atoms, frames, chrome_texts(self.atoms, frames), self.stats)
        self.dictations = events.get(sources["dictation"], []) if sources["dictation"] else []
        self.said = [A.dictations_in(self.atoms, i, self.dictations) for i in range(len(self.atoms))]
        # Model input: every region's lines, then the lines that stayed put (headers, titles).
        self.lines = [[line for _, region, pinned in doc for line in region + pinned] for doc in self.docs]


def read_data(args, config):
    if args.file:
        return E.load_export(args.file)
    start = datetime.combine(args.day, time()).astimezone()
    end = datetime.combine(args.day + timedelta(days=1), time()).astimezone()
    return E.fetch_export(config["activitywatch_url"], start, end)


def detail(n, day, i, label, config):
    atom, regions, said = day.atoms[i], day.docs[i], day.said[i]
    prev = day.atoms[i - 1] if i else None
    nxt = day.atoms[i + 1] if i + 1 < len(day.atoms) else None
    out = [f"## Atom {n}: {A.clock(atom['start'])}–{A.clock(atom['end'])} · "
           f"{A.duration(atom['end'] - atom['start'])} · {A.place_label(atom)}", ""]
    out.append(f"Mark: {label or 'focus'}")
    out.append(f"Before: {A.place_label(prev)} · {A.subject(prev, config)[:60]}" if prev else "Before: -")
    out.append(f"After: {A.place_label(nxt)} · {A.subject(nxt, config)[:60]}" if nxt else "After: -")
    out += ["", "Window titles:"] + [f"- {t}" for t in atom["titles"]]
    urls = A.urls_in(atom)
    if urls:
        out += ["", "Pages:"] + [f"- {u}" for u in urls]
    out += ["", "Said:" if said else "Said: nothing"]
    out += [f"- {A.clock(E.stamp(d))} {d['data'].get('text', '')}" for d in said]
    out += ["", f"Screen: {len(day.frames[i])} frames with line positions" + ("" if regions else ", nothing kept")]
    for r, lines, pinned in regions:
        out += ["", f"Region x {r[0]}–{r[1]}: {len(lines)} lines", "```text"]
        out += [A.masked(l) for l in lines] + [f"[fixed] {A.masked(t)}" for t in pinned] + ["```"]
    return "\n".join(out) + "\n"


def list_row(n, day, i, label, config):
    atom = day.atoms[i]
    return (f"{n:4}  {A.clock(atom['start'])}–{A.clock(atom['end'])} {A.duration(atom['end'] - atom['start']):>7}  "
            f"{A.place_label(atom):22.22} {A.subject(atom, config)[:50]:50.50}  said {len(day.said[i]):2}  "
            f"screen {sum(len(l) for _, l, _ in day.docs[i]):4}  {label}")


def atoms_command(args, config):
    """One line per atom; the full text of every atom goes to out_dir/atoms-<day>.md."""
    day = Day(config, read_data(args, config))
    labels = A.marks(day.atoms, config)
    if args.show:
        for n in args.show:
            print(detail(n, day, n - 1, labels[n - 1], config))
        return
    # Atoms are numbered over the whole export; --from/--to only limit what is listed.
    first = datetime.fromtimestamp(day.atoms[0]["start"]).date()
    lo = datetime.combine(first, args.since).astimezone().timestamp() if args.since else float("-inf")
    hi = datetime.combine(first, args.until).astimezone().timestamp() if args.until else float("inf")
    shown = [i for i, a in enumerate(day.atoms) if a["end"] >= lo and a["start"] < hi]
    out = Path(config["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"atoms-{first}.md"
    path.write_text(f"# Atoms {first}\n\n{len(day.atoms)} atoms · {dict(day.stats)}\n\n"
                    + "\n".join(detail(i + 1, day, i, labels[i], config) for i in shown), encoding="utf-8")
    listed = [i for i in shown if args.all or not A.hidden(day.atoms[i], day.said[i], config)]
    for i in listed:
        print(list_row(i + 1, day, i, labels[i], config))
    left = [i for i in shown if i not in set(listed)]
    print(f"\n{len(listed)} atoms listed; {len(left)} hidden "
          f"({A.duration(sum(day.atoms[i]['end'] - day.atoms[i]['start'] for i in left))}, "
          f"min_atom_seconds={config['min_atom_seconds']}; --all lists them)")
    print(f"full text: --show N, or {path}")


def finished_since(config, model, now):
    """Where `sessions --finished` starts reading: the end of the last processed session, or
    first_lookback_hours back."""
    last = last_end(Path(config["out_dir"]), model)
    return last if last is not None else now - config["first_lookback_hours"] * 3600


def ended_sessions(export, config, since, now):
    """Sessions that started after since and are over: a full break has passed without
    presence. Presence before since is the tail of the session already processed."""
    sources = config["sources"]
    events = E.by_source(export, sources["window"], config["hostname"])
    break_seconds = config["session_break_minutes"] * 60
    return [(s, e) for s, e in sessions(E.presence(events, sources), break_seconds)
            if s >= since and now - e > break_seconds]


def run_hook(command):
    """A function that runs command with a digest path and reports success."""
    def run(path):
        done = subprocess.run(shlex.split(command) + [str(path)])
        if done.returncode:
            log(f"on_session failed (exit {done.returncode}) for {path}; retried on the next run")
        return done.returncode == 0
    return run


def sessions_command(args, config):
    """The audit of every session in the data, merged into the streams in out_dir."""
    if args.model:
        config["llm"]["group_model"] = config["llm"]["describe_model"] = args.model
    model = config["llm"]["group_model"].split("/")[-1]
    out = Path(config["out_dir"])
    out.mkdir(parents=True, exist_ok=True)
    lock = open(out / ".lock", "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("another smithub sessions run is in progress; nothing to do")
        return
    now = time_.time()
    if not args.finished:
        audit(args, config, out, model, now)
        return
    # On a timer, a run that fails (no model, a model error, the network) would redo all its work
    # a minute later. Wait instead: 1, 2, 4… minutes after each failure, at most retry_max_minutes.
    retry = out / f"retry-{model}.json"
    state = json.loads(retry.read_text()) if retry.exists() else {"attempts": 0, "next_try": 0}
    if now < state["next_try"]:
        log(f"after {state['attempts']} failed runs, waiting until {A.clock(state['next_try'])} "
            f"(last error: {state.get('error')}); delete {retry} to try now")
        return
    try:
        audit(args, config, out, model, now)
    except Exception as error:
        attempts = state["attempts"] + 1
        delay = min(60 * 2 ** (attempts - 1), config["retry_max_minutes"] * 60)
        retry.write_text(json.dumps({"attempts": attempts, "next_try": now + delay,
                                     "error": f"{type(error).__name__}: {error}"[:500]}))
        raise
    if retry.exists():
        retry.unlink()


def audit(args, config, out, model, now):
    """Find the sessions, describe them with the model, write the streams, hand over digests."""
    break_seconds = config["session_break_minutes"] * 60
    if args.finished:
        since = finished_since(config, model, now)
        export = E.fetch_export(config["activitywatch_url"], datetime.fromtimestamp(since).astimezone(),
                                datetime.fromtimestamp(now).astimezone())
        spans = ended_sessions(export, config, since, now)
        until = spans[-1][1] if spans else None
    else:
        export = read_data(args, config)
        spans, until = None, None
    found_tasks, found_sessions = [], []
    day = None
    if spans != []:
        try:
            day = Day(config, export, until)
        except NoFocus as error:
            log(error)
    if day:
        spans = sessions(day.present, break_seconds) if spans is None else spans
        cut = cutter(secrets(day, config))
        pipeline = Pipeline(config)
    for start, end in spans or []:
        listed = [i for i, a in enumerate(day.atoms)
                  if start <= a["start"] < end and not A.hidden(a, day.said[i], config)] if day else []
        if listed:
            tasks, session = pipeline.session(start, end, listed, day.atoms, day.said, day.lines, cut, log)
            found_tasks += tasks
            found_sessions.append(session)
        elif args.finished:
            # Recorded without a model call, so the next run starts after it.
            found_sessions.append(empty_session(start, end))
    results, by_id = write_streams(out, model, found_tasks, found_sessions)
    log(f"{len(found_sessions)} sessions processed; {out / f'sessions-{model}.md'} and {out / f'tasks-{model}.md'}")
    if config["on_session"]:
        left = deliver(out, model, [s["session_start"] for s in found_sessions if s["tasks"]], results, by_id,
                       run_hook(config["on_session"]))
        if left:
            raise SystemExit(f"{left} sessions not handed to on_session yet")


def secrets(day, config):
    """Secrets gitleaks finds in everything that may reach the model."""
    if not config["secret_scan"]:
        log("secret_scan is off: screen text and dictations go to the model as captured")
        return set()
    texts = (["\n".join(l) for l in day.lines] + [d["data"].get("text", "") for d in day.dictations]
             + ["\n".join(a["titles"] + a["urls"]) for a in day.atoms])
    found = secrets_in(texts, config["gitleaks"])
    log(f"gitleaks: {len(found)} secret strings will be cut out")
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(prog="smithub", description=__doc__)
    parser.add_argument("--config", help="config file (default: $SMITHUB_CONFIG, ./config.json, "
                                         "~/.config/smithub/config.json)")
    commands = parser.add_subparsers(dest="command", required=True)

    def with_source(sub, finished=False):
        source = sub.add_mutually_exclusive_group(required=True)
        source.add_argument("--file", type=Path, help="ActivityWatch export (.json or .json.gz)")
        source.add_argument("--day", type=date.fromisoformat, help="read this day from the running ActivityWatch")
        if finished:
            source.add_argument("--finished", action="store_true",
                                help="read the running ActivityWatch since the last processed session and "
                                     "process the sessions that have ended; for a timer")
        return sub

    atoms = with_source(commands.add_parser("atoms", help=atoms_command.__doc__))
    atoms.add_argument("--from", dest="since", type=time.fromisoformat, help="list atoms from this time")
    atoms.add_argument("--to", dest="until", type=time.fromisoformat, help="list atoms up to this time")
    atoms.add_argument("--show", type=int, nargs="+", metavar="N", help="print these atoms in full")
    atoms.add_argument("--all", action="store_true", help="also list atoms the config hides")
    sessions_ = with_source(commands.add_parser("sessions", help=sessions_command.__doc__), finished=True)
    sessions_.add_argument("--model", help="model for grouping and describing, instead of the config's")

    args = parser.parse_args(argv)
    config = C.load(args.config)
    {"atoms": atoms_command, "sessions": sessions_command}[args.command](args, config)


if __name__ == "__main__":
    main()
