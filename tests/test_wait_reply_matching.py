"""`--kind reply` accepts every mail form that closes an ask."""
import argparse
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agent" / "src"))

from jinx import mail, wait


def msg(kind: str, re: str = "m0000001-1", summary: str = "RESOLVED: m0000001-1"):
    env = mail.Envelope(
        id="m0000002-1",
        **{"from": "s0002"},
        to=["s0001"],
        kind=kind,
        re=re,
        sent="2026-01-01T00:00:00+00:00",
        summary=summary,
    )
    return mail.Message(name="m0000002-1.yaml", env=env, sent_ns=2)


class WaitReplyMatchingTests(unittest.TestCase):
    def args(self):
        return argparse.Namespace(sender=None, kind="reply", for_id="m0000001-1")

    def test_reply_matches(self):
        self.assertTrue(wait._matches(msg("reply", summary="done"), self.args(), set()))

    def test_resolved_tell_matches_reply_kind(self):
        self.assertTrue(wait._matches(msg("tell"), self.args(), set()))

    def test_ack_and_nack_close_asks(self):
        self.assertTrue(wait._matches(msg("ack", summary="ok"), self.args(), set()))
        self.assertTrue(wait._matches(msg("nack", summary="no"), self.args(), set()))

    def test_unrelated_tell_does_not_match(self):
        self.assertFalse(wait._matches(msg("tell", re="m0000003-1", summary="hello"), self.args(), set()))


class PendingHostTests(unittest.TestCase):
    def test_pending_host_detects_request_without_response(self):
        import tempfile
        from jinx import mail

        with tempfile.TemporaryDirectory() as tmp:
            office = mail.Office(tmp)
            session = office.new_session("waiting", sid="s0001")
            (session.dir / "jinx_request.yaml").write_text("type: llm_generate\n", encoding="utf-8")
            self.assertTrue(wait._pending_host(office, ["s0001"]))
            (session.dir / "jinx_response.yaml").write_text("{}\n", encoding="utf-8")
            self.assertFalse(wait._pending_host(office, ["s0001"]))


if __name__ == "__main__":
    unittest.main()
