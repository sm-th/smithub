import unittest
from datetime import datetime, timedelta, timezone

from smithub import atoms as A
from smithub import config as C
from smithub import events as E

T0 = datetime(2030, 1, 7, 10, tzinfo=timezone.utc)

# A terminal whose titles read "host > workspace > #pane > task", with a busy marker that blinks.
CONFIG = C.merged(C.DEFAULTS, {
    "places": [{"app": "Term", "pattern": r"(?:^| > )(?P<id>#[0-9a-f]{6})(?: > |$)"}],
    "title_rewrites": [{"app": "Term", "pattern": r"\* > ", "replace": "* "}],
    "window_managers": ["Tiler"],
})


def window_events(*specs, gap=0):
    """Window events from (app, title, seconds), back to back."""
    out, t = [], T0
    for app, title, seconds in specs:
        out.append({"timestamp": t.isoformat(), "duration": seconds, "data": {"app": app, "title": title}})
        t += timedelta(seconds=seconds + gap)
    return out


def atom(app, title, start, seconds, place=None):
    return {"app": app, "key": (app, place or title), "start": start, "end": start + seconds,
            "title": title, "titles": [title], "place": place}


class BuildAtomsTest(unittest.TestCase):
    def test_a_blinking_marker_does_not_split_focus(self):
        atoms = A.build_atoms(window_events(("Term", "host > w > * task", 10), ("Term", "host > w > * > task", 10),
                                            ("Term", "host > w > * task", 10)), CONFIG)
        self.assertEqual(len(atoms), 1)
        self.assertEqual(atoms[0]["end"] - atoms[0]["start"], 30)

    def test_renamed_task_in_the_same_place_stays_one_atom_with_both_titles(self):
        atoms = A.build_atoms(window_events(("Term", "host > w > #123abc > old task", 60),
                                            ("Term", "host > w > #123abc > new task", 60)), CONFIG)
        self.assertEqual(len(atoms), 1)
        self.assertEqual(atoms[0]["titles"], ["host > w > #123abc > old task", "host > w > #123abc > new task"])
        self.assertEqual(A.subject(atoms[0], CONFIG), "new task")
        self.assertEqual(A.place_label(atoms[0]), "Term #123abc")

    def test_switching_places_makes_one_atom_per_focus(self):
        atoms = A.build_atoms(window_events(("Term", "h > a > #aaaaaa > x", 5), ("Term", "h > b > #bbbbbb > y", 5),
                                            ("Term", "h > a > #aaaaaa > x", 5)), CONFIG)
        self.assertEqual([a["place"] for a in atoms], ["#aaaaaa", "#bbbbbb", "#aaaaaa"])

    def test_without_place_rules_every_title_is_its_own_focus(self):
        atoms = A.build_atoms(window_events(("Term", "h > a > #aaaaaa > x", 5), ("Term", "h > a > #aaaaaa > y", 5)),
                              C.DEFAULTS)
        self.assertEqual(len(atoms), 2)
        self.assertIsNone(atoms[0]["place"])

    def test_long_hole_splits_the_same_window(self):
        atoms = A.build_atoms(window_events(("Browser", "page", 60), ("Browser", "page", 60),
                                            gap=CONFIG["join_gap_seconds"] + 1), CONFIG)
        self.assertEqual(len(atoms), 2)

    def test_the_latest_title_is_the_one_shown_after_going_back(self):
        atoms = A.build_atoms(window_events(("Term", "h > #aaaaaa > one", 5), ("Term", "h > #aaaaaa > two", 5),
                                            ("Term", "h > #aaaaaa > one", 5)), CONFIG)
        self.assertEqual(A.subject(atoms[0], CONFIG), "one")

    def test_pages_lose_credentials_query_and_fragment(self):
        atom_ = {"urls": ["https://user:pass@example.com/a?token=x#access_token=y", "https://example.com/a"]}
        self.assertEqual(A.urls_in(atom_), ["https://example.com/a"])


class PresenceTest(unittest.TestCase):
    def test_dictation_and_calls_keep_presence_without_input(self):
        sources = dict(C.DEFAULTS["sources"], dictation="voice", presence=["calls"])
        events = {
            "aw-watcher-afk": [{"timestamp": "2030-01-07T10:00:00Z", "duration": 60, "data": {"status": "not-afk"}},
                               {"timestamp": "2030-01-07T10:01:00Z", "duration": 900, "data": {"status": "afk"}}],
            "voice": [{"timestamp": "2030-01-07T10:02:00Z", "duration": 30, "data": {}}],
            "calls": [{"timestamp": "2030-01-07T10:05:00Z", "duration": 300, "data": {}}],
        }
        self.assertEqual([round(b - a) for a, b in E.presence(events, sources)], [60, 30, 300])

    def test_buckets_of_one_machine_lose_the_host_suffix(self):
        export = {"buckets": {"aw-watcher-window_my-laptop.local": {"events": [1]},
                              "aw-watcher-afk_my-laptop.local": {"events": [2]},
                              "aw-watcher-afk_desktop": {"events": [3]},
                              "aw-stopwatch": {"events": [4]}}}
        self.assertEqual(E.by_source(export, "aw-watcher-window"),
                         {"aw-watcher-window": [1], "aw-watcher-afk": [2], "aw-stopwatch": [4]})

    def test_window_data_of_two_machines_needs_a_hostname(self):
        export = {"buckets": {"aw-watcher-window_laptop": {"events": [1]},
                              "aw-watcher-window_desktop": {"events": [2]}}}
        with self.assertRaises(SystemExit):
            E.by_source(export, "aw-watcher-window")
        self.assertEqual(E.by_source(export, "aw-watcher-window", "desktop"), {"aw-watcher-window": [2]})


class MarksTest(unittest.TestCase):
    def test_short_atoms_are_labelled_not_dropped(self):
        seq = [atom("Browser", "Docs", 0, 10),
               atom("Browser", "docs.example", 10, 1),
               atom("Browser", "Docs", 11, 10),
               atom("Tiler", "", 21, 1),
               atom("Browser", "Welcome", 22, 1),
               atom("Term", "a", 23, 30, "#aaaaaa"),
               atom("Term", "b", 53, 1, "#bbbbbb"),
               atom("Term", "c", 54, 20, "#cccccc"),
               atom("Notes", "Start", 74, 1),
               atom("Term", "c", 75, 20, "#cccccc"),
               atom("Notes", "Start", 95, 1),
               atom("Browser", "Docs", 96, 9)]
        self.assertEqual(A.marks(seq, CONFIG), [
            "", "title change", "", "wm or system", "wm transit", "", "place on the way", "",
            "possible miss and back", "", "possible miss", ""])

    def test_short_atoms_are_hidden_unless_something_was_said(self):
        brief = atom("Term", "a", 0, 8, "#aaaaaa")
        self.assertTrue(A.hidden(brief, [], CONFIG))
        self.assertFalse(A.hidden(brief, [{"data": {"text": "Points one and two are done"}}], CONFIG))
        self.assertFalse(A.hidden(atom("Term", "a", 0, 12, "#aaaaaa"), [], CONFIG))
        self.assertTrue(A.hidden(atom("Tiler", "", 0, 30), [], CONFIG))

    def test_window_manager_settings_window_is_a_normal_atom(self):
        settings = atom("Tiler", "Layouts", 0, 40)
        self.assertFalse(A.hidden(settings, [], CONFIG))
        self.assertEqual(A.marks([settings], CONFIG), [""])


class AttachTest(unittest.TestCase):
    t0 = 1_900_000_000

    def when(self, s):
        return datetime.fromtimestamp(self.t0 + s, timezone.utc).isoformat()

    def two_places(self):
        return [atom("Term", "a", self.t0, 60, "#aaaaaa"), atom("Term", "b", self.t0 + 60, 60, "#bbbbbb")]

    def test_frame_captured_after_a_switch_goes_to_the_new_place(self):
        frames = [{"timestamp": self.when(s), "duration": 1, "data": {"app": "Term", "lines": [], "s": s}}
                  for s in (59.5, 60.5)]
        per_atom = A.frames_by_atom(self.two_places(), frames)
        self.assertEqual([[f["s"] for f in fs] for fs in per_atom], [[59.5], [60.5]])

    def test_a_dictation_at_a_switch_belongs_to_one_atom(self):
        seq = self.two_places()
        said = [{"timestamp": self.when(60.5), "duration": 3, "data": {"text": "next"}}]
        self.assertEqual([len(A.dictations_in(seq, i, said)) for i in range(2)], [0, 1])


class ConfigTest(unittest.TestCase):
    def test_a_partial_nested_section_keeps_the_other_defaults(self):
        config = C.merged(C.DEFAULTS, {"llm": {"backend": "omp"}, "sources": {"dictation": "voice"}})
        self.assertEqual(config["llm"]["backend"], "omp")
        self.assertEqual(config["llm"]["parallel_calls"], C.DEFAULTS["llm"]["parallel_calls"])
        self.assertEqual(config["sources"]["window"], "aw-watcher-window")


if __name__ == "__main__":
    unittest.main()
