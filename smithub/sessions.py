"""Work sessions and their results: an audit of what was done in each, with the tasks behind it.

A session is a stretch of presence with no break longer than session_break_minutes. Each
session is processed on its own, with nothing carried over:

1. its atoms, without the ones the config hides;
2. one model call groups them into tasks, and tasks into projects, from what each atom says
   about itself: time, window, page and the person's dictation (no screen text);
3. one model call per task writes what was done, from the task's atoms in full: the
   dictations verbatim and the stitched screen text;
4. one model call per project lists everything done in the session, each with a status
   (shipped, done, in progress, dropped, explored) and the facts behind it.
"""

import json
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

from . import atoms as A
from .llm import ask

GROUP = """Below are all atoms of one work session of a person, in time order. An atom is a span of time when they looked at one window.
Each atom has: number, time, duration, app and window title, page address, and the person's own words ("said", dictated).
{HINTS}
Group the atoms into the tasks the person worked on in this session, and each task into a project.
- A task is one concrete piece of work with its own result: "buy a domain" and "move the website to the new domain" are
  two tasks; "fix a crash on startup" and "publish the repository" are two.
- A project is the larger effort tasks belong to, such as "website" or "mobile app". A project usually has several tasks.
A task can span several windows and apps, and one window (for example a terminal or an AI agent's chat) can serve several
tasks one after another: split by what the person says and what the work is, not by window. An atom usually belongs to
one task; to two if it clearly serves both (for example the window is one task and the person's words are about another).
Every atom must be in at least one task. Small service atoms (password manager, system settings, stray windows) go to
the task they served if the neighbouring atoms show it; otherwise to a task named "Other" (in {LANGUAGE}).

Write names and descriptions in {LANGUAGE}. Reply with JSON only:
{"tasks": [{"project": "project name", "name": "short task name", "about": "one line: what the work is", "atoms": [numbers]}]}

Atoms of the session:
"""

DESCRIBE = """Below are all atoms of one task from one work session, in time order: spans of time when the person looked at a window of this task.
Each has the window title, the person's own words ("Said:", dictated) and the screen text.

How to read the data:
- "Said:" is the person's own words. Their decisions, requirements and questions matter most.
- Screen text is OCR with errors. Where it shows an AI agent's answers, write the agent's actions as the agent's, not
  the person's; do not retell agents' service lines (memory, status, cost, "finished").
- If the person corrected themselves ("rather…"), take the corrected version.
{HINTS}
Write in {LANGUAGE}, in detail:
1. Goal: one or two sentences.
2. Course of work: step by step, with times and atom numbers (#N): what the person did, what an agent did, what came out.
3. The person's decisions and requirements: each separately, with the atom.
4. Result by the end of the session and what is still open.

Never reproduce passwords, codes, tokens, card numbers or logins: write "[hidden]". Only what is in the data; no guesses;
if something is unclear, say so.

"""

MERGE = """Below are descriptions of the parts of one task from one session, in order. Merge them into one description
of the same format (goal, course of work with times and atom numbers, the person's decisions, result and what is open),
losing nothing. Write in {LANGUAGE}.

"""

DONE = """Below are the tasks of one project from one work session of a person and what happened in each. List everything
they did in this session that has an outcome, as an audit they can check: things built, delivered or set up, actions
completed (a payment, a registration, a purchase, a message that mattered), work started but not finished, things tried
and dropped, questions explored. Work an AI agent did on the person's request counts as theirs. One item per thing or
action; merge versions of one thing into one item (releases v0.1.0–v0.1.2 of one program are one item with its history).
Only what the tasks say.

Each item has a status:
- shipped: delivered where it is used: a published release, a running service, merged code, a published page,
  firmware on the device, a configuration on the live system, an account or integration in use;
- done: an action completed (paid, registered, bought, sent, configured once);
- in progress: started and not delivered; say how far it got (open pull request, local commits, tested only against
  mocks, draft) and why it stands still, if the tasks show it;
- dropped: tried and given up; say why;
- explored: looked into without a result yet.

For each item pull out the facts: concrete things from the tasks, not ideas about how to write. Keep who did what: the
person's own decisions and words are theirs; what an agent did, found or proposed is the agent's. Leave a list empty
when the tasks have nothing for it.

Write the values in {LANGUAGE} (status stays one of the English words above). Reply with JSON only:
{"done": [{"what": "one line, concrete: name, version, or the action",
           "status": "shipped | done | in progress | dropped | explored",
           "where": "where it ended up: the release page, the server, the device, the URL, the account; empty if nowhere",
           "does": "1-3 sentences of facts: what it is or what was done",
           "state": "how well it works or how far it got, with the reason in a few words",
           "tasks": ["task ids"],
           "problems": ["what went wrong or got in the way: symptom, cause if found, numbers"],
           "tried": [{"what": "an approach, option or tool that was tried", "result": "worked / did not work / unclear, and why"}],
           "how": ["how it works inside: the mechanism, algorithm, data flow, the non-obvious part"],
           "decisions": ["a decision and its reason, and whose it was"],
           "open": ["what is still unknown or not done; the next step if the tasks show one"]}]}

"""

STATUS_ORDER = ["shipped", "done", "in progress", "dropped", "explored"]


def prompt(template, config):
    """A prompt with the output language and the user's notes about their apps filled in."""
    hints = "".join(line + "\n" for line in config["app_hints"])
    return template.replace("{LANGUAGE}", config["output_language"]).replace("{HINTS}\n", hints)


def sessions(present, break_seconds):
    """Presence spans joined when the break between them is no longer than break_seconds."""
    out = []
    for start, end in sorted(present):
        if out and start - out[-1][1] <= break_seconds:
            out[-1][1] = max(out[-1][1], end)
        else:
            out.append([start, end])
    return out


def card(n, atom, said):
    """What an atom says about itself, for grouping: no screen text."""
    lines = [f"#{n} {A.clock(atom['start'])} {A.duration(atom['end'] - atom['start'])} {atom['app']}: {atom['title']}"]
    urls = A.urls_in(atom)
    if urls:
        lines.append("page: " + ", ".join(urls[:3]))
    lines += ["said: " + d["data"].get("text", "") for d in said]
    return "\n".join(lines)


def full(n, atom, said, lines):
    """An atom with everything: header, dictations, stitched screen text."""
    out = [f"### Atom #{n} · {A.clock(atom['start'])}–{A.clock(atom['end'])} · "
           f"{A.duration(atom['end'] - atom['start'])} · {atom['app']} — {atom['title']}"]
    urls = A.urls_in(atom)
    if urls:
        out.append("Page: " + ", ".join(urls[:5]))
    out += ["Said: " + d["data"].get("text", "") for d in said]
    out += ["Screen text:"] + [A.masked(line) for line in lines] if lines else ["Screen text: none"]
    return "\n".join(out)


def json_list(answer, field):
    """The list under field in the JSON object of a model's answer; ValueError if there is none."""
    match = re.search(r"\{.*\}", answer, re.S)
    value = json.loads(match.group(0)).get(field) if match else None
    if not isinstance(value, list):
        raise ValueError(f'no "{field}" list in the answer')
    return value


class Pipeline:
    """Model steps for one run; the config decides the models, language and where the cache is."""

    def __init__(self, config):
        self.config = config
        self.llm = config["llm"]
        self.cache = Path(config["out_dir"]) / "cache"

    def ask(self, text, model, field=None):
        """The answer as text, or the list under field when the answer must be JSON; an answer
        that is not is never cached, so a rerun asks again."""
        if field is None:
            return ask(text, self.llm[model], self.llm, self.cache)
        return json_list(ask(text, self.llm[model], self.llm, self.cache, check=lambda a: json_list(a, field)), field)

    def group(self, session_cards, numbers):
        """Tasks of one session, checked: known atoms only, every atom somewhere."""
        tasks = self.ask(prompt(GROUP, self.config) + "\n\n".join(session_cards), "group_model", "tasks")
        known = set(numbers)
        for task in tasks:
            task["atoms"] = sorted({n for n in task.get("atoms", []) if n in known})
        missing = sorted(known - {n for task in tasks for n in task["atoms"]})
        if missing:
            tasks.append({"name": "Not assigned by the model", "about": "atoms missing from the model's answer",
                          "atoms": missing})
        return sorted((t for t in tasks if t["atoms"]), key=lambda t: t["atoms"][0])

    def describe(self, task, texts):
        """What was done in one task, from its atoms in full; split into parts if too long."""
        limit = self.llm["max_prompt_chars"]
        parts, current = [], []
        for text in texts:
            if current and sum(map(len, current)) + len(text) > limit:
                parts.append(current)
                current = []
            current.append(text)
        parts.append(current)
        head = prompt(DESCRIBE, self.config) + f"Task: {task['name']} — {task['about']}\n\n"
        if len(parts) == 1:
            return self.ask(head + "\n\n".join(parts[0]), "describe_model")
        pieces = [self.ask(head + f"(Part {k + 1} of {len(parts)}: describe only this part.)\n\n" + "\n\n".join(p),
                           "describe_model") for k, p in enumerate(parts)]
        joined = "\n\n".join(f"=== Part {k + 1} ===\n{p}" for k, p in enumerate(pieces))
        return self.ask(prompt(MERGE, self.config) + joined, "describe_model")

    def done_in(self, project, tasks):
        """Everything done in one project of one session, from its tasks' descriptions."""
        text = "\n\n".join(f"# id {t['id']} · {t['name']} ({t['from']}–{t['to']})\n{t['description']}" for t in tasks)
        items = self.ask(prompt(DONE, self.config) + f"Project: {project}\n\n" + text, "describe_model", "done")
        return [dict(item, project=project) for item in items]

    def session(self, start, end, listed, atoms, said, lines, cut, log):
        """Tasks and the audit of one session; listed are indexes of its atoms."""
        name = session_name(start, end)
        log(f"session {name}: {len(listed)} atoms, grouping")
        tasks = self.group([cut(card(i + 1, atoms[i], said[i])) for i in listed], [i + 1 for i in listed])
        log(f"session {name}: {len(tasks)} tasks, describing")
        texts = lambda t: [cut(full(n, atoms[n - 1], said[n - 1], lines[n - 1])) for n in t["atoms"]]
        with ThreadPoolExecutor(self.llm["parallel_calls"]) as pool:
            descriptions = list(pool.map(lambda t: self.describe(t, texts(t)), tasks))
        for k, (task, text) in enumerate(zip(tasks, descriptions), 1):
            task.update(description=text, session=name, session_start=start,
                        id=f"{datetime.fromtimestamp(start):%Y-%m-%dT%H:%M}/{k}",
                        minutes=round(sum(atoms[n - 1]["end"] - atoms[n - 1]["start"] for n in task["atoms"]) / 60),
                        **{"from": A.clock(atoms[task["atoms"][0] - 1]["start"]),
                           "to": A.clock(atoms[task["atoms"][-1] - 1]["end"])})
        projects = {}
        for task in tasks:
            projects.setdefault(task.get("project") or "-", []).append(task)
        log(f"session {name}: {len(projects)} projects, listing what was done")
        with ThreadPoolExecutor(self.llm["parallel_calls"]) as pool:
            done = [item for items in pool.map(lambda kv: self.done_in(*kv), projects.items()) for item in items]
        return tasks, {"session": name, "session_start": start, "end": end, "atoms": len(listed), "done": done,
                       "tasks": [t["id"] for t in tasks]}


def session_name(start, end):
    return f"{datetime.fromtimestamp(start):%Y-%m-%d %H:%M}–{datetime.fromtimestamp(end):%H:%M}"


def empty_session(start, end):
    """A session with nothing left to describe after hiding short and system atoms."""
    return {"session": session_name(start, end), "session_start": start, "end": end, "atoms": 0,
            "done": [], "tasks": []}


def update_stream(path, new, redone, order):
    """Rewrite a JSON-lines stream: records of the sessions just processed replace earlier ones."""
    old = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    records = sorted([r for r in old if r["session_start"] not in redone] + new, key=order)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records), encoding="utf-8")
    return records


def tasks_markdown(tasks):
    md = []
    for t in tasks:
        md += [f"## {t.get('project') or '-'} / {t['name']}", "",
               f"{t['id']} · {t['from']}–{t['to']} · {t['minutes']} min · atoms {', '.join(f'#{n}' for n in t['atoms'])}",
               "", t["about"], "", re.sub(r"(?m)^(#+)", r"\1##", t["description"]), ""]
    return "\n".join(md)


def sessions_markdown(results, by_id):
    md = []
    for s in results:
        md += [f"# Session {s['session']}", "", "## Done", ""]
        for b in sorted(s["done"], key=lambda b: STATUS_ORDER.index(b["status"]) if b.get("status") in STATUS_ORDER else 9):
            md += ["", f"### [{b.get('status', '?')}] {b['project']} / {b['what']}", ""]
            md += [line for line in (b.get("where"), b.get("does"), f"_{b.get('state', '')}_ · {', '.join(b.get('tasks', []))}")
                   if line]
            for key, label in (("problems", "Problems"), ("how", "How it works"), ("decisions", "Decisions"),
                               ("open", "Open")):
                if b.get(key):
                    md += ["", f"**{label}**"] + [f"- {item}" for item in b[key]]
            if b.get("tried"):
                md += ["", "**Tried**"] + [f"- {t['what']} → {t['result']}" for t in b["tried"]]
        md += ["" if s["done"] else "-", "", "## Tasks", ""]
        for task_id in s["tasks"]:
            t = by_id.get(task_id)
            if t:
                md.append(f"- {t['from']}–{t['to']} · {t['minutes']} min · {t.get('project') or '-'} / {t['name']} ({task_id})")
        md.append("")
    return "\n".join(md)


def write_streams(out, model, found_tasks, found_sessions):
    """Update tasks-<model> and sessions-<model> (.jsonl and .md) in out; return all session
    records and the tasks by id."""
    redone = {s["session_start"] for s in found_sessions}
    tasks = update_stream(out / f"tasks-{model}.jsonl", found_tasks, redone,
                          lambda t: (t["session_start"], t["atoms"][0]))
    results = update_stream(out / f"sessions-{model}.jsonl", found_sessions, redone, lambda s: s["session_start"])
    by_id = {t["id"]: t for t in tasks}
    (out / f"tasks-{model}.md").write_text(tasks_markdown(tasks), encoding="utf-8")
    (out / f"sessions-{model}.md").write_text(sessions_markdown(results, by_id), encoding="utf-8")
    return results, by_id


def last_end(out, model):
    """When the last processed session ended, or None if none was."""
    path = out / f"sessions-{model}.jsonl"
    ends = [json.loads(line)["end"] for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
    return max(ends, default=None)


def deliver(out, model, new_starts, results, by_id, run):
    """Hand every newly processed session, and every one whose earlier hand-over failed, to run
    (a function of the digest path that returns True on success), oldest first. Sessions not
    yet handed over are kept in pending-<model>.json; returns how many are left there."""
    state = out / f"pending-{model}.json"
    pending = sorted(set(json.loads(state.read_text()) if state.exists() else []) | set(new_starts))
    records = {r["session_start"]: r for r in results}
    digests = out / f"digests-{model}"
    digests.mkdir(parents=True, exist_ok=True)
    state.write_text(json.dumps(pending))
    left = list(pending)
    for start in pending:
        if start in records:
            path = digests / f"{datetime.fromtimestamp(start):%Y-%m-%dT%H-%M}.md"
            path.write_text(sessions_markdown([records[start]], by_id), encoding="utf-8")
            if not run(path):
                break
        left.remove(start)
    state.write_text(json.dumps(left))
    return len(left)
