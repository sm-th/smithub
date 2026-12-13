"""Reading ActivityWatch data and working out when the person was present."""

import gzip
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path


def stamp(event):
    """An event's start as a Unix timestamp."""
    return datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).timestamp()


def load_export(path):
    """An export file: {"start", "end", "buckets": {name: {"events": [...]}}}, plain or gzipped."""
    raw = Path(path).read_bytes()
    return json.loads(gzip.decompress(raw) if str(path).endswith(".gz") else raw)


def fetch_export(base_url, start, end):
    """All buckets between start and end from a running ActivityWatch, in the shape of an export file."""
    def get(path):
        with urllib.request.urlopen(base_url + path) as response:
            return json.load(response)
    query = urllib.parse.urlencode({"start": start.isoformat(), "end": end.isoformat(), "limit": -1})
    return {"start": start.isoformat(), "end": end.isoformat(), "buckets": {
        name: dict(meta, events=get(f"/buckets/{urllib.parse.quote(name, safe='')}/events?{query}"))
        for name, meta in get("/buckets/").items()}}


def by_source(export, window, hostname=None):
    """Events per bucket name, "_<hostname>" suffix dropped, from one machine only.

    Window events of two machines cannot be read as one focus, so buckets of other machines are
    left out. The machine is hostname, or the only one that has a window bucket.
    """
    names = list(export["buckets"])
    if not hostname:
        hosts = sorted(n[len(window) + 1:] for n in names if n.startswith(window + "_"))
        if len(hosts) > 1:
            raise SystemExit(f"window data from several machines ({', '.join(hosts)}); set \"hostname\" in the config")
        hostname = hosts[0] if hosts else None
    out = {}
    for name in names:
        if hostname and name.endswith("_" + hostname):
            source = name[:-len(hostname) - 1]
        elif "_" not in name:
            source = name
        else:
            continue
        out.setdefault(source, []).extend(export["buckets"][name]["events"])
    return out


def union(intervals):
    """Overlapping or touching intervals merged, sorted."""
    out = []
    for start, end in sorted(intervals):
        if out and start <= out[-1][1]:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def presence(events, sources):
    """When the person was there: keyboard or mouse input (not AFK), or any presence source.

    AFK only means no input; while dictating or on a call there is no input but there is
    attention, so those sources count as presence too.
    """
    spans = [(stamp(e), stamp(e) + e["duration"]) for e in events.get(sources["afk"], [])
             if e["data"].get("status") == "not-afk"]
    for name in sources.get("presence") or []:
        spans += [(stamp(e), stamp(e) + e["duration"]) for e in events.get(name, [])]
    if sources.get("dictation"):
        spans += [(stamp(e), stamp(e) + e["duration"]) for e in events.get(sources["dictation"], [])]
    return union(spans)


def clip(window_events, present):
    """Window events cut to the present intervals."""
    out = []
    for event in sorted(window_events, key=stamp):
        start, end = stamp(event), stamp(event) + event["duration"]
        for lo, hi in present:
            a, b = max(start, lo), min(end, hi)
            if b > a:
                out.append(dict(event, duration=b - a,
                                timestamp=datetime.fromtimestamp(a, timezone.utc).isoformat()))
    return out
