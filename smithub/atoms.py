"""Atoms: one continuous focus on one window, tab or place inside an app.

Opening six tabs in a minute gives six atoms. Grouping atoms into tasks is a separate step.
"""

import re
import urllib.parse
from datetime import datetime

from .events import stamp


def place_of(app, title, config):
    """The stable place id in the title (e.g. a terminal pane) and the match, or (None, None)."""
    for rule in config["places"]:
        if rule.get("app") in (None, app):
            match = re.search(rule["pattern"], title)
            if match:
                return match.group("id"), match
    return None, None


def rewritten(app, title, config):
    for rule in config["title_rewrites"]:
        if rule.get("app") in (None, app):
            title = re.sub(rule["pattern"], rule["replace"], title)
    return title


def focus_key(app, title, config):
    """What one focus is on: the place id when the title has one, else app and title."""
    place, _ = place_of(app, title, config)
    return (app, place) if place else (app, rewritten(app, title, config))


def build_atoms(events, config):
    """Consecutive window events with the same focus key, joined into atoms.

    Each atom keeps the titles it showed, in order of first appearance, so a topic renamed inside
    one place stays visible; "title" is the latest one. The URLs the window watcher read with them
    are kept too.
    """
    atoms = []
    for event in sorted(events, key=stamp):
        app = event["data"].get("app", "")
        title = event["data"].get("title", "")
        url = event["data"].get("url")
        key = focus_key(app, title, config)
        start = stamp(event)
        end = start + event["duration"]
        last = atoms[-1] if atoms else None
        if last and last["key"] == key and start - last["end"] <= config["join_gap_seconds"]:
            last["end"] = max(last["end"], end)
            last["title"] = title
            if title not in last["titles"]:
                last["titles"].append(title)
        else:
            last = {"key": key, "app": app, "start": start, "end": end, "title": title, "titles": [title],
                    "urls": [], "place": place_of(app, title, config)[0]}
            atoms.append(last)
        if url and url not in last["urls"]:
            last["urls"].append(url)
    return atoms


def frames_by_atom(atoms, frames):
    """Screen frames with line positions, per atom: same app, captured while it had focus.

    A frame captured after an atom ended belongs to the next atom, not to the one that ended.
    """
    out, i = [[] for _ in atoms], 0
    for frame in sorted(frames, key=stamp):
        t = stamp(frame)
        while i < len(atoms) and atoms[i]["end"] <= t:
            i += 1
        if i < len(atoms) and atoms[i]["start"] - 1 <= t and "lines" in frame["data"] \
                and frame["data"].get("app") == atoms[i]["app"]:
            out[i].append(frame["data"])
    return out


def dictations_in(atoms, i, dictations):
    """Dictations that started during atom i (1 s slack), each given to one atom only."""
    atom = atoms[i]
    gap_before = i == 0 or atoms[i - 1]["end"] < atom["start"] - 1
    start = atom["start"] - 1 if gap_before else atom["start"]
    end = min(atom["end"] + 1, atoms[i + 1]["start"] if i + 1 < len(atoms) else float("inf"))
    return sorted((d for d in dictations if start <= stamp(d) < end), key=stamp)


def is_system(atom, config):
    """A system prompt, or a window manager's untitled overlay."""
    return atom["app"] in config["system_apps"] or (
        atom["app"] in config["window_managers"] and not atom["title"].strip())


def hidden(atom, said, config):
    """Left out of lists and sessions: system windows, and atoms shorter than min_atom_seconds
    unless something was dictated in them."""
    if is_system(atom, config):
        return True
    if said and config["keep_atoms_with_dictation"]:
        return False
    return atom["end"] - atom["start"] < config["min_atom_seconds"]


def marks(atoms, config):
    """What a short atom probably was; nothing is dropped, the reader decides.

    wm or system: a window manager's overlay or a system prompt;
    wm transit: a short atom next to one, focus passing while the window manager switches;
    title change: the same window changed its title (a page loading, a section clicked);
    place on the way: a place inside the same app passed while moving between places;
    possible miss (and back): another window for a moment.
    """
    out = []
    for i, atom in enumerate(atoms):
        prev = atoms[i - 1] if i else None
        nxt = atoms[i + 1] if i + 1 < len(atoms) else None
        if is_system(atom, config):
            out.append("wm or system")
        elif atom["end"] - atom["start"] >= config["miss_seconds"]:
            out.append("")
        elif any(n and is_system(n, config) for n in (prev, nxt)):
            out.append("wm transit")
        elif prev and prev["app"] == atom["app"]:
            out.append("place on the way" if atom["place"] else "title change")
        elif prev and nxt and prev["key"] == nxt["key"]:
            out.append("possible miss and back")
        else:
            out.append("possible miss")
    return out


def masked(text):
    """URL query strings in screen text often carry tokens; keep the path, drop the query."""
    return re.sub(r"\?\S{8,}", "?…", text)


def page(url):
    """A URL without credentials, query and fragment: they can carry tokens."""
    parts = urllib.parse.urlsplit(url)
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc.rpartition("@")[2], parts.path, "", ""))


def urls_in(atom):
    """Pages the window showed during the atom, in order, without repeats."""
    return list(dict.fromkeys(page(u) for u in atom.get("urls", []) if u))


def subject(atom, config):
    """What the window was about: for a place, the title after its id; else the title."""
    title = atom["title"]
    place, match = place_of(atom["app"], title, config)
    return title[match.end():].strip(" >") or title if place else title


def place_label(atom):
    return " ".join(p for p in (atom["app"], atom["place"]) if p)


def clock(seconds):
    return datetime.fromtimestamp(seconds).strftime("%H:%M:%S")


def duration(seconds):
    seconds = round(seconds)
    return f"{seconds // 60}m{seconds % 60:02d}s" if seconds >= 60 else f"{seconds}s"
