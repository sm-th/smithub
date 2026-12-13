"""Screen text per atom, stitched from OCR frames.

The frames captured during an atom are split into regions by vertical gutters, interface
chrome is dropped, and each region is stitched into one document: rows are read top to bottom
and merged with what was already collected, so scrolling, new terminal output and re-rendering
add text instead of repeating it.

A frame is {"app", "window": {"w", "h"}, "lines": [{"t": text, "x", "y", "w", "h"}]}, with
coordinates in points inside the window.
"""

import difflib
import re
from collections import Counter

CHROME_PLACES = 3  # text or a region seen in this many places of an app is chrome...
CHROME_SHARE = 0.3  # ...when the text shows in at least this share of the app's frames
GUTTER_FREE = 0.9  # a column is a gutter when no text crosses it in this share of frames
GUTTER_MIN = 12  # points
SAME_LINE = 0.85  # OCR variants of one line are at least this similar
NEAR_ROWS = 60  # how far back and ahead a new row is compared with collected rows


def words(text):
    """Words of three or more letters: survives OCR jitter, digits and symbols."""
    return " ".join(re.findall(r"[^\W\d_]{3,}", text.lower()))


def norm(text):
    return re.sub(r"\W+", " ", text).strip().lower()


def text_key(text):
    return words(text) or norm(text)


def numbers_masked(key):
    return re.sub(r"\d+", "#", key)


def similar(a, b):
    """OCR variants of one line: close enough, and no conflicting numbers."""
    da, db = re.sub(r"\D", "", a), re.sub(r"\D", "", b)
    if da and db and da != db:
        return False
    return difflib.SequenceMatcher(None, a, b).ratio() >= SAME_LINE


# Chrome and regions ---------------------------------------------------------------

def chrome_texts(atoms, frames_per_atom):
    """Per app, texts shown in many places (tabs, pages, panes) and many frames."""
    places, hits, frames, sample = {}, Counter(), Counter(), {}
    for atom, frames_ in zip(atoms, frames_per_atom):
        app = atom["app"]
        frames[app] += len(frames_)
        for frame in frames_:
            keys = {text_key(line["t"]) for line in frame["lines"]} - {""}
            for line in frame["lines"]:
                sample.setdefault((app, text_key(line["t"])), line["t"])
            for key in keys:
                hits[(app, key)] += 1
                places.setdefault((app, key), set()).add(atom["key"])
    return {(app, key): sample[(app, key)] for (app, key), seen in places.items()
            if len(seen) >= CHROME_PLACES and hits[(app, key)] >= CHROME_SHARE * frames[app]}


def gutters(frames, width):
    """Split [0, width) into regions at columns that text almost never crosses."""
    free = [0] * (width + 2)
    for lines in frames:
        delta = [0] * (width + 2)
        for line in lines:
            delta[max(0, min(width, line["x"]))] += 1
            delta[max(0, min(width + 1, line["x"] + line["w"] + 1))] -= 1
        covered = 0
        for x in range(width + 1):
            covered += delta[x]
            free[x] += covered == 0
    runs, start = [], None
    for x in range(width + 2):
        open_ = x <= width and free[x] >= GUTTER_FREE * len(frames)
        if open_ and start is None:
            start = x
        elif not open_ and start is not None:
            if x - start >= GUTTER_MIN:
                runs.append((start, x))
            start = None
    cuts = [0] + [(a + b) // 2 for a, b in runs] + [width]
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if b - a >= 30]


def inside(line, region):
    return region[0] <= line["x"] + line["w"] / 2 < region[1]


def overlaps(r, c):
    """Two column ranges are the same region: they overlap by 80 % of the wider one."""
    return min(r[1], c[1]) - max(r[0], c[0]) >= 0.8 * max(r[1] - r[0], c[1] - c[0])


# Stitching ------------------------------------------------------------------------

def shift(prev, cur):
    """Vertical scroll between frames from long lines that occur once in each; None if unclear."""
    count_prev, count_cur = Counter(l["n"] for l in prev), Counter(l["n"] for l in cur)
    where = {l["n"]: l for l in prev if count_prev[l["n"]] == 1 and len(l["n"]) >= 12}
    votes = Counter(where[l["n"]]["y"] - l["y"] for l in cur
                    if count_cur[l["n"]] == 1 and l["n"] in where
                    and abs(where[l["n"]]["x"] - l["x"]) <= 20)
    if not votes:
        return None
    best = votes.most_common(1)[0][0]
    return best if sum(n for d, n in votes.items() if abs(d - best) <= 3) >= 2 else None


def fixed_points(frames):
    """Grid points where the same words stay put while the text around them scrolls."""
    stay, move = Counter(), Counter()
    for prev, cur in zip(frames, frames[1:]):
        dy = shift(prev, cur)
        if not dy:
            continue
        for line in cur:
            def at(y):
                return any(abs(p["x"] - line["x"]) <= 15 and abs(p["y"] - y) <= 6
                           and p["k"] == line["k"] for p in prev)
            point = (round(line["x"] / 20), round(line["y"] / 8))
            if at(line["y"]):
                stay[point] += 1
            elif at(line["y"] + dy):
                move[point] += 1
    return {p for p, n in stay.items() if n >= 2 and n > move[p]}


def near_point(line, points):
    x, y = round(line["x"] / 20), round(line["y"] / 8)
    return any((x + i, y + j) in points for i in (-1, 0, 1) for j in (-1, 0, 1))


def visual_rows(lines):
    """Lines read top to bottom; lines on one visual row joined left to right."""
    rows = []
    for line in sorted(lines, key=lambda l: (l["y"], l["x"])):
        if rows and abs(rows[-1][0]["y"] - line["y"]) <= 4:
            rows[-1].append(line)
        else:
            rows.append([line])
    return ["   ".join(l["t"] for l in sorted(row, key=lambda l: l["x"])) for row in rows]


def merge(doc, keys, rows, stats):
    """Merge one frame's rows into the collected document, keeping order.

    Rows the document already has nearby (exactly or as an OCR variant) are skipped;
    a row that only extends a recent one (typing) or differs from it only in numbers
    (timers, counters) replaces it; the rest are inserted where the alignment puts them.
    """
    new_keys = [norm(r) for r in rows]
    in_frame = Counter(numbers_masked(k) for k in new_keys)
    merged, merged_keys = [], []
    matcher = difflib.SequenceMatcher(None, keys, new_keys, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag != "insert":
            merged += doc[i1:i2]
            merged_keys += keys[i1:i2]
        if tag not in ("insert", "replace"):
            continue
        ahead = keys[i2:i2 + NEAR_ROWS]
        for row, key in zip(rows[j1:j2], new_keys[j1:j2]):
            behind = range(max(0, len(merged_keys) - NEAR_ROWS), len(merged_keys))
            if any(key == o or similar(key, o) for o in ahead) \
                    or any(key == merged_keys[i] or similar(key, merged_keys[i]) for i in behind):
                stats["near duplicates"] += 1
                continue
            hit = next((i for i in reversed(behind) if in_frame[numbers_masked(key)] == 1 and (
                numbers_masked(merged_keys[i]) == numbers_masked(key)
                or (len(merged_keys[i]) >= 3 and key.startswith(merged_keys[i])))), None)
            if hit is not None:
                stats["typing" if key.startswith(merged_keys[hit]) else "updated in place"] += 1
                merged[hit], merged_keys[hit] = row, key
                continue
            merged.append(row)
            merged_keys.append(key)
    return merged, merged_keys


def stitch_region(frames, stats):
    fixed = fixed_points(frames)
    doc, keys, pinned, previous = [], [], {}, None
    for lines in frames:
        body = [l for l in lines if not near_point(l, fixed)]
        pinned.update({l["k"]: l["t"] for l in lines if near_point(l, fixed)})
        rows = visual_rows(body)
        if rows == previous:
            continue
        previous = rows
        doc, keys = merge(doc, keys, rows, stats)
    stats["lines"] += len(doc)
    return doc, list(pinned.values())


def tiny(text):
    return len(re.sub(r"\W", "", text)) < 3


def atom_documents(atoms, frames_per_atom, chrome, stats):
    """Per atom, a list of (region, lines, pinned lines); chrome is what chrome_texts found."""
    parts = []
    for atom, frames in zip(atoms, frames_per_atom):
        cleaned = []
        for frame in frames:
            kept = []
            for line in frame["lines"]:
                key = text_key(line["t"])
                if tiny(line["t"]):
                    stats["too short"] += 1
                elif (atom["app"], key) in chrome:
                    stats["chrome lines"] += 1
                else:
                    kept.append(dict(line, x=round(line["x"]), w=round(line["w"]), k=key, n=norm(line["t"])))
            cleaned.append(kept)
        width = round(max((f["window"]["w"] for f in frames), default=0))
        regions = gutters(cleaned, width) if frames else []
        parts.append([(r, [[l for l in f if inside(l, r)] for f in cleaned]) for r in regions])

    # A region is chrome when its words are shared by many places (a sidebar lists the
    # same items in every tab), or when regions at the same columns mostly were.
    shared, flagged, seen = {}, {}, {}
    for atom, regions in zip(atoms, parts):
        for r, frames in regions:
            seen.setdefault(atom["app"], []).append(r)
            for key in {l["k"] for f in frames for l in f}:
                shared.setdefault((atom["app"], (r[0] + r[1]) // 200, key), set()).add(atom["key"])
    for atom, regions in zip(atoms, parts):
        for r, frames in regions:
            keys = {l["k"] for f in frames for l in f}
            common = sum(len(shared[(atom["app"], (r[0] + r[1]) // 200, k)]) >= CHROME_PLACES
                         for k in keys)
            if keys and common >= 0.5 * len(keys):
                flagged.setdefault(atom["app"], []).append(r)
    docs = []
    for atom, regions in zip(atoms, parts):
        out = []
        for r, frames in regions:
            hits = sum(overlaps(r, c) for c in flagged.get(atom["app"], []))
            if hits >= CHROME_PLACES and hits >= 0.5 * sum(overlaps(r, c) for c in seen[atom["app"]]):
                stats["chrome regions"] += 1
                continue
            lines, pinned = stitch_region(frames, stats)
            if lines or pinned:
                out.append((r, lines, pinned))
        docs.append(out)
    return docs
