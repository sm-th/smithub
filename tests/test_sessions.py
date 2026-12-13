import json
import tempfile
import unittest
from pathlib import Path

from smithub import config as C
from smithub.redact import cutter, secrets_in
from smithub.sessions import GROUP, Pipeline, json_list, prompt, update_stream


class FakePipeline(Pipeline):
    def __init__(self, answer):
        super().__init__(C.DEFAULTS)
        self.answer = answer

    def ask(self, text, model, field=None):
        return json_list(self.answer, field) if field else self.answer


class GroupTest(unittest.TestCase):
    def test_atoms_the_model_skipped_or_invented_are_fixed(self):
        answer = 'Here you go: {"tasks": [{"project": "p", "name": "a", "about": "", "atoms": [1, 2, 99]},' \
                 ' {"project": "p", "name": "b", "about": "", "atoms": [77]}]}'
        tasks = FakePipeline(answer).group(["#1", "#2", "#3"], [1, 2, 3])
        self.assertEqual([(t["name"], t["atoms"]) for t in tasks], [("a", [1, 2]), ("Not assigned by the model", [3])])


class PromptTest(unittest.TestCase):
    def test_language_and_app_hints_are_filled_in(self):
        config = C.merged(C.DEFAULTS, {"output_language": "German", "app_hints": ["Term titles are host > pane > task."]})
        text = prompt(GROUP, config)
        self.assertIn("Write names and descriptions in German.", text)
        self.assertIn("Term titles are host > pane > task.\nGroup the atoms", text)
        self.assertNotIn("{", text.split('Reply with JSON only:')[0])

    def test_no_hints_leave_no_blank_line(self):
        self.assertIn('("said", dictated).\nGroup the atoms', prompt(GROUP, C.DEFAULTS))


class StreamTest(unittest.TestCase):
    def test_a_rerun_session_replaces_its_records_and_keeps_the_others(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.jsonl"
            order = lambda r: r["session_start"]
            update_stream(path, [{"session_start": 1, "v": "old"}, {"session_start": 2, "v": "old"}], {1, 2}, order)
            records = update_stream(path, [{"session_start": 2, "v": "new"}], {2}, order)
            self.assertEqual([(r["session_start"], r["v"]) for r in records], [(1, "old"), (2, "new")])
            self.assertEqual(len(path.read_text().splitlines()), 2)
            json.loads(path.read_text().splitlines()[1])


class CutterTest(unittest.TestCase):
    def test_a_secret_inside_a_longer_one_does_not_leave_a_tail(self):
        cut = cutter({"abc", "abc123secret"})
        self.assertEqual(cut("token=abc123secret"), "token=[secret]")

    def test_a_scan_that_fails_stops_the_run(self):
        with self.assertRaises(RuntimeError):
            secrets_in(["nothing here"], "false")


if __name__ == "__main__":
    unittest.main()
