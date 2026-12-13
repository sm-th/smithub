import argparse
import http.server
import json
import tempfile
import threading
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from smithub import cli
from smithub import config as C
from smithub.cli import ended_sessions
from smithub.llm import openai_compatible
from smithub.sessions import deliver, empty_session

T0 = 1_900_000_000
CONFIG = C.DEFAULTS  # session_break_minutes 15


def afk(start, seconds, status="not-afk"):
    return {"timestamp": datetime.fromtimestamp(T0 + start, timezone.utc).isoformat(), "duration": seconds,
            "data": {"status": status}}


def export(*events):
    return {"buckets": {"aw-watcher-window_laptop": {"events": []},
                        "aw-watcher-afk_laptop": {"events": list(events)}}}


class EndedSessionsTest(unittest.TestCase):
    def test_only_sessions_after_since_and_followed_by_a_full_break(self):
        data = export(afk(0, 600),          # tail of the session already processed
                      afk(2000, 600),       # over: ended at 2600, more than 15 min before now
                      afk(4000, 300))       # ended at 4300, less than 15 min before now
        spans = ended_sessions(data, CONFIG, since=T0 + 600, now=T0 + 4300 + 600)
        self.assertEqual(spans, [(T0 + 2000, T0 + 2600)])

    def test_nothing_is_over_while_presence_continues(self):
        spans = ended_sessions(export(afk(0, 3000)), CONFIG, since=T0 - 1, now=T0 + 3000 + 60)
        self.assertEqual(spans, [])


class DeliverTest(unittest.TestCase):
    def setUp(self):
        self.out = Path(tempfile.mkdtemp())
        self.results = [dict(empty_session(T0, T0 + 600), tasks=["t1"]), dict(empty_session(T0 + 3600, T0 + 4200), tasks=["t2"])]

    def test_a_failed_hand_over_is_retried_on_the_next_run_and_not_repeated_after(self):
        calls = []
        left = deliver(self.out, "m", [T0, T0 + 3600], self.results, {}, lambda p: calls.append(p.name) or False)
        self.assertEqual(left, 2)
        self.assertEqual(len(calls), 1)  # stops at the first failure, keeps the order
        left = deliver(self.out, "m", [], self.results, {}, lambda p: calls.append(p.name) or True)
        self.assertEqual(left, 0)
        self.assertEqual(len(calls), 3)
        self.assertEqual(deliver(self.out, "m", [], self.results, {}, lambda p: calls.append(p.name) or True), 0)
        self.assertEqual(len(calls), 3)


class Recorder(http.server.BaseHTTPRequestHandler):
    seen = {}

    def do_POST(self):
        Recorder.seen = {"path": self.path, "headers": dict(self.headers),
                         "body": json.loads(self.rfile.read(int(self.headers["Content-Length"])))}
        reply = json.dumps({"choices": [{"message": {"content": " ok "}}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    def log_message(self, *args):
        pass


class OpenAICompatibleTest(unittest.TestCase):
    def test_the_key_from_a_file_goes_in_the_configured_header(self):
        server = http.server.HTTPServer(("127.0.0.1", 0), Recorder)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            key = Path(tempfile.mkdtemp()) / "key"
            key.write_text("s3cret\n")
            llm = dict(C.DEFAULTS["llm"], base_url=f"http://127.0.0.1:{server.server_port}/v1/",
                       api_key_file=str(key), api_key_header="X-Mesh-Authentication", thinking=None)
            self.assertEqual(openai_compatible("hi", "some-model", llm, None), "ok")
        finally:
            server.shutdown()
        self.assertEqual(Recorder.seen["path"], "/v1/chat/completions")
        self.assertEqual(Recorder.seen["headers"].get("X-Mesh-Authentication"), "Bearer s3cret")
        self.assertNotIn("Authorization", Recorder.seen["headers"])
        self.assertNotIn("reasoning_effort", Recorder.seen["body"])


class BackoffTest(unittest.TestCase):
    def test_failed_runs_wait_longer_each_time_and_a_success_clears_the_wait(self):
        config = C.merged(C.DEFAULTS, {"out_dir": tempfile.mkdtemp()})
        args = argparse.Namespace(finished=True, model=None)
        clock, runs, fail = [T0], [], [True]

        def audit(*_):
            runs.append(clock[0] - T0)
            if fail[0]:
                raise RuntimeError("no model")

        with mock.patch.object(cli, "audit", audit), mock.patch.object(cli.time_, "time", lambda: clock[0]):
            for at, failing in ((0, True), (30, True), (60, True), (120, True), (180, False), (181, False)):
                clock[0], fail[0] = T0 + at, failing
                try:
                    cli.sessions_command(args, config)
                except RuntimeError:
                    pass
        # 0 fails, waits 1 min; 60 fails, waits 2 min; 180 succeeds; 181 runs at once.
        self.assertEqual(runs, [0, 60, 180, 181])


if __name__ == "__main__":
    unittest.main()
