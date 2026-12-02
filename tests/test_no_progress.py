"""No-progress hard stop: a stuck model cannot loop forever.

Regression for the runaway loop where a model emits repetitive junk with no
parseable final ```yaml block ("goal. no. _goal. no. _goal. no. ..." style),
is told "goal not reached; run continues" every round, never counts a dead
round, and even has the hard cap extended. Such a run must end.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".agent" / "src"))

from jinx import prompts, runner


def _empty_jinx():
    return {
        "state": {"task": "t", "facts": [], "scores": [], "debt": [], "open": [],
                  "exit_ready": False, "deadlock": False},
        "protocol": {},
    }


def _noop_update(round_no=1):
    return {"state": {
        "scores": [{"round": round_no, "approach": "same",
                    "requirements": {"goal": False}, "pass_count": 0, "all_pass": False}],
        "exit_ready": False, "deadlock": False,
    }}


class NoStateStreakTests(unittest.TestCase):
    def test_missing_block_increments_no_state_streak(self):
        ledger = runner._new_ledger()
        jinx = _empty_jinx()
        for expected in (1, 2, 3, 4):
            closed = runner._close_round(jinx, None, ledger, None, expected, [])
            jinx = closed["jinx"]
            self.assertFalse(closed["applied"])
            self.assertEqual(ledger["no_state_streak"], expected)
            self.assertEqual(ledger["no_progress_streak"], expected)
        self.assertGreaterEqual(ledger["no_state_streak"], runner.NO_STATE_CAP)

    def test_unparseable_degenerate_text_is_not_a_state_block(self):
        # The exact reported symptom: repetitive junk, no yaml block.
        self.assertIsNone(runner.parse_state_block("goal. no. _goal. no. _goal. no. _goal. no. _goal. no."))

    def test_applied_block_resets_no_state_streak(self):
        ledger = runner._new_ledger()
        jinx = _empty_jinx()
        runner._close_round(jinx, None, ledger, None, 1, [])
        runner._close_round(jinx, None, ledger, None, 2, [])
        self.assertEqual(ledger["no_state_streak"], 2)
        closed = runner._close_round(jinx, _noop_update(3), ledger, None, 3, [])
        self.assertTrue(closed["applied"])
        self.assertEqual(ledger["no_state_streak"], 0)

    def test_novel_tool_result_resets_no_progress_streak(self):
        ledger = runner._new_ledger()
        ledger["no_progress_streak"] = 3
        ledger["round_novel"] = 1
        runner._close_round(_empty_jinx(), None, ledger, None, 1, [])
        self.assertEqual(ledger["no_progress_streak"], 0)

    def test_no_state_streak_is_not_reset_by_novel_tools_alone(self):
        # Tools without a recorded state block still cannot make a run finishable.
        ledger = runner._new_ledger()
        ledger["round_novel"] = 1
        runner._close_round(_empty_jinx(), None, ledger, None, 1, [])
        self.assertEqual(ledger["no_state_streak"], 1)
        self.assertEqual(ledger["no_progress_streak"], 0)


class AppliedNoopTests(unittest.TestCase):
    def test_applied_but_noop_rounds_accumulate_dead_streak(self):
        # A valid block every round but no new evidence and no score progress is
        # not "progress"; dead rounds accumulate so the loop can stop.
        ledger = runner._new_ledger()
        jinx = _empty_jinx()
        last_dead_streak = 0
        for round_no in range(1, runner.NO_PROGRESS_CAP + 2):
            closed = runner._close_round(jinx, _noop_update(round_no), ledger, None, round_no, [])
            jinx = closed["jinx"]
            last_dead_streak = ledger["dead_streak"]
        self.assertGreaterEqual(last_dead_streak, runner.NO_PROGRESS_CAP)

    def test_applied_noop_blocks_exit_noop_marker_does_not_count_as_progress(self):
        self.assertTrue(runner._is_noop_score({"approach": "no-op", "plan": "nothing new left to run"}))


class CapAndPromptTests(unittest.TestCase):
    def test_caps_are_small_and_positive(self):
        self.assertGreaterEqual(runner.NO_PROGRESS_CAP, 1)
        self.assertGreaterEqual(runner.NO_STATE_CAP, 1)
        self.assertLessEqual(runner.NO_PROGRESS_CAP, runner.DEAD_ROUND_CAP + 4)

    def test_abort_prompt_names_the_stop(self):
        text = prompts.NO_PROGRESS_ABORT % {"rnd": 4, "streak": 4}
        self.assertIn("JINX_DEADLOCK", text)
        self.assertIn("no-progress", text)

    def test_ledger_restores_streaks_and_validates_them(self):
        run_state = {"rounds": {"no_state_streak": 3, "no_progress_streak": 2}}
        ledger = runner._ledger_of(run_state)
        self.assertEqual(ledger["no_state_streak"], 3)
        self.assertEqual(ledger["no_progress_streak"], 2)
        # A truncated / hostile value reads as 0, not a crash.
        run_state = {"rounds": {"no_state_streak": "x", "no_progress_streak": -5}}
        ledger = runner._ledger_of(run_state)
        self.assertEqual(ledger["no_state_streak"], 0)
        self.assertEqual(ledger["no_progress_streak"], 0)


if __name__ == "__main__":
    unittest.main()
