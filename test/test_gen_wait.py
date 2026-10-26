"""gen.generate's wait on a PromptForge job: a configurable cap (default far above the slowest legitimate job), a heartbeat log,
and no cap when disabled. PromptForge (gen._req) and the clock are faked: no GPU, no model, no network, no real sleeping.

Run: .venv/bin/python -m unittest discover -s test
"""
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "server"))
os.environ.setdefault("SCENEFORGE_DATA", tempfile.mkdtemp(prefix="sf-test-"))

from core import gen  # noqa: E402


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def monotonic(self):
        return self.t

    def sleep(self, s):
        self.t += s


def run_generate(running_for_s, env=None, beats=None):
    """generate() against a job that reports 'running' until `running_for_s` fake seconds have passed, then 'done'."""
    clock = FakeClock()

    def fake_req(base, path, body=None, timeout=60):
        if path == "/api/generate":
            return json.dumps({"job_id": "j1"}).encode()
        if path.startswith("/api/job/"):
            if clock.t >= running_for_s:
                return json.dumps({"status": "done", "images": ["a.png"]}).encode()
            return json.dumps({"status": "running"}).encode()
        return b"PNGDATA"

    with mock.patch.object(gen, "_req", fake_req), mock.patch.object(gen.time, "monotonic", clock.monotonic), \
            mock.patch.object(gen.time, "sleep", clock.sleep), mock.patch.object(gen.logger, "warning", lambda msg, *a: beats.append(msg % a) if beats is not None else None), \
            mock.patch.dict(os.environ, env or {}):
        if not env:
            os.environ.pop("SCENEFORGE_PF_TIMEOUT_S", None)
        return gen.generate({"x": 1})


class GenerateWaitTest(unittest.TestCase):
    def test_a_430_second_job_is_not_cut_off_by_the_default(self):
        png, result = run_generate(430)
        self.assertEqual(png, b"PNGDATA")
        self.assertEqual(result["status"], "done")

    def test_the_cap_is_configurable_and_raises_with_the_last_status(self):
        with self.assertRaises(RuntimeError) as ctx:
            run_generate(10_000, {"SCENEFORGE_PF_TIMEOUT_S": "60"})
        self.assertIn("timed out after 60s", str(ctx.exception))
        self.assertIn("last status: running", str(ctx.exception))

    def test_zero_disables_the_cap(self):
        png, _ = run_generate(5_000, {"SCENEFORGE_PF_TIMEOUT_S": "0"})
        self.assertEqual(png, b"PNGDATA")

    def test_a_garbage_value_falls_back_to_the_default(self):
        png, _ = run_generate(430, {"SCENEFORGE_PF_TIMEOUT_S": "soon"})
        self.assertEqual(png, b"PNGDATA")

    def test_a_slow_job_logs_heartbeats(self):
        beats = []
        run_generate(100, beats=beats)
        self.assertGreaterEqual(len(beats), 2)
        self.assertIn("still running", beats[0])


if __name__ == "__main__":
    unittest.main()
