"""Read-only host-pending and no-double-drive checks for `python .agent/jinx.py --peek --stalled`."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agent" / "src"))

from jinx import mail, team


class StalledRowsTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.office = mail.Office(self._tmp.name)
        self.now = 1000.0

    def tearDown(self):
        self._tmp.cleanup()

    def _session(self, sid: str, *, pid: int | None = None, state: str = "working", kind: str = "llm_generate"):
        session = self.office.new_session("task", sid=sid)
        card_path = session.dir / "card.yaml"
        card = mail.load_yaml(card_path.read_text(encoding="utf-8"))
        card["state"] = state
        if pid is not None:
            card["pid"] = pid
        mail.atomic_write(card_path, mail.dump_yaml(card))
        (session.dir / "jinx_run_state.yaml").write_text("waiting_for: llm_generate\n", encoding="utf-8")
        (session.dir / "jinx_request.yaml").write_text(f"type: {kind}\n", encoding="utf-8")
        req = session.dir / "jinx_request.yaml"
        os.utime(req, (self.now - 60, self.now - 60))
        return session

    def test_dead_driver_is_safe_to_resume(self):
        session = self._session("s0001", pid=99999999)
        rows = team.stalled_rows(self.office, now=self.now, min_age_s=0)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row["id"], session.sid)
        self.assertTrue(row["needs_host_drive"])
        self.assertFalse(row["driver_alive"])
        self.assertTrue(row["safe_to_resume"])
        self.assertEqual(row["resume"], f"{self.office.cmd} --session s0001")

    def test_live_driver_is_not_safe_to_resume(self):
        session = self._session("s0002")
        (session.dir / "gate.json").write_text(json.dumps({"pid": os.getpid(), "state": "active"}), encoding="utf-8")
        rows = team.stalled_rows(self.office, now=self.now, min_age_s=0)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["driver_alive"])
        self.assertFalse(rows[0]["safe_to_resume"])

    def test_response_done_missing_run_state_and_unknown_type_are_excluded(self):
        answered = self._session("s0003")
        (answered.dir / "jinx_response.yaml").write_text("{}\n", encoding="utf-8")
        done = self._session("s0004", state="done")
        no_run = self._session("s0005")
        (no_run.dir / "jinx_run_state.yaml").unlink()
        unknown = self._session("s0006", kind="not-drivable")
        self.assertEqual(team.stalled_rows(self.office, now=self.now, min_age_s=0), [])
        self.assertEqual(done.sid, "s0004")
        self.assertEqual(unknown.sid, "s0006")


if __name__ == "__main__":
    unittest.main()
