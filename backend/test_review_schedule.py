"""Deterministic scheduling tests; no database or model calls are needed."""

import copy
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

from backend.review_schedule import build_review_queue


def utc(value):
    return datetime.fromisoformat(value).replace(tzinfo=timezone.utc)


def session(identifier, completed="2026-10-01 09:00:00", correct=True,
            purpose="practice", due=None, hint=0, **extra):
    item = {
        "id": identifier, "student_id": "1", "plan_id": 10,
        "source_attempt_id": 100, "question_index": 2,
        "question": {"knowledge_point": "链表插入", "answer": "private answer"},
        "reason": "概念不清", "completed_at": completed,
        "purpose": purpose, "review_due_at": due, "hint_level": hint,
        "result": {"attempt_id": 1000 + identifier,
                   "answers": [{"gradable": True, "is_correct": correct,
                                "student_answer": "private response"}]},
    }
    item.update(extra)
    return item


class ReviewScheduleTests(unittest.TestCase):
    def queue(self, sessions, feedback=None, now="2026-12-01 00:00:00"):
        return build_review_queue(sessions, feedback or [], utc(now))

    def passes(self):
        return [
            session(1),
            session(2, "2026-10-02 01:00:00", purpose="review", due="2026-10-01 16:00:00"),
            session(3, "2026-10-05 01:00:00", purpose="review", due="2026-10-04 16:00:00"),
            session(4, "2026-10-12 01:00:00", purpose="review", due="2026-10-11 16:00:00"),
        ]

    def test_first_correct_practice_starts_next_beijing_calendar_day(self):
        self.assertEqual(self.queue([session(1, correct=False)]), [])
        self.assertEqual(self.queue([session(1, purpose="review")]), [])
        entry = self.queue([session(1)], now="2026-10-01 15:59:59")[0]
        self.assertEqual(entry["due_at"], "2026-10-01 16:00:00")
        self.assertEqual(entry["streak"], 0)
        self.assertFalse(entry["is_due"])
        self.assertTrue(self.queue([session(1)], now="2026-10-01 16:00:00")[0]["is_due"])
        evening = self.queue([session(1, "2026-10-01 17:00:00")])[0]
        self.assertEqual(evening["due_at"], "2026-10-02 16:00:00")

    def test_intervals_are_one_three_seven_fourteen_and_then_fourteen(self):
        events = self.passes()
        expected = ["2026-10-01 16:00:00", "2026-10-04 16:00:00",
                    "2026-10-11 16:00:00", "2026-10-25 16:00:00"]
        for count, due in enumerate(expected, 1):
            entry = self.queue(events[:count])[0]
            self.assertEqual(entry["due_at"], due)
            self.assertEqual(entry["streak"], count - 1)
        self.assertEqual(self.queue(events)[0]["status"], "间隔复习连续通过")
        events.append(session(5, "2026-10-26 01:00:00", purpose="review", due=expected[-1]))
        entry = self.queue(events)[0]
        self.assertEqual(entry["streak"], 4)
        self.assertEqual(entry["due_at"], "2026-11-08 16:00:00")

    def test_ordinary_early_same_day_and_stale_slot_correct_do_not_advance(self):
        events = self.passes()[:2]
        expected = self.queue(events)[0]
        for event in [
            session(3, "2026-10-06 01:00:00"),
            session(3, "2026-10-02 02:00:00", purpose="review", due=expected["due_at"]),
            session(3, "2026-10-06 01:00:00", purpose="review", due="2026-10-01 16:00:00"),
        ]:
            self.assertEqual(self.queue(events + [event])[0], expected)

    def test_late_review_schedules_from_actual_completion_date(self):
        events = [session(1), session(2, "2026-10-10 01:00:00", purpose="review", due="2026-10-01 16:00:00")]
        self.assertEqual(self.queue(events)[0]["due_at"], "2026-10-12 16:00:00")

    def test_later_incorrect_work_resets_independent_streak(self):
        for purpose in ("practice", "review"):
            events = self.passes() + [session(5, "2026-10-13 01:00:00", correct=False, purpose=purpose)]
            entry = self.queue(events)[0]
            self.assertEqual(entry["streak"], 0)
            self.assertEqual(entry["due_at"], "2026-10-13 16:00:00")
            self.assertEqual(entry["last_attempt_id"], 1005)

    def test_assisted_due_review_resets_and_reschedules_next_day(self):
        for hint in (1, 2):
            events = self.passes()[:2] + [session(3, "2026-10-05 01:00:00", purpose="review",
                                                       due="2026-10-04 16:00:00", hint=hint)]
            entry = self.queue(events)[0]
            self.assertEqual(entry["streak"], 0)
            self.assertEqual(entry["due_at"], "2026-10-05 16:00:00")

    def test_original_feedback_suspends_and_withdrawal_restores(self):
        events = self.passes()
        original = self.queue(events)[0]
        report = {"plan_id": 10, "practice_id": 0, "question_index": 2, "status": "pending"}
        suspended = self.queue(events, [report])[0]
        self.assertTrue(suspended["suspended"])
        self.assertFalse(suspended["is_due"])
        self.assertEqual(suspended["status"], "待核实")
        self.assertEqual(suspended["due_at"], original["due_at"])
        self.assertEqual(suspended["streak"], 3)
        self.assertEqual(self.queue(events, [{**report, "status": "withdrawn"}])[0], original)

    def test_specific_feedback_excludes_only_that_session_and_reconstructs(self):
        events = self.passes()
        report = {"plan_id": 10, "practice_id": 2, "question_index": 0}
        entry = self.queue(events, [report])[0]
        self.assertEqual(entry["streak"], 0)
        self.assertEqual(entry["due_at"], "2026-10-01 16:00:00")
        self.assertFalse(entry["suspended"])
        self.assertEqual(self.queue(events)[0]["streak"], 3)
        self.assertEqual(self.queue(events, [{**report, "practice_id": 1}]), [])

    def test_duplicate_attempt_cannot_count_twice(self):
        events = self.passes()[:2]
        duplicate = session(3, "2026-10-05 01:00:00", purpose="review", due="2026-10-04 16:00:00")
        duplicate["result"]["attempt_id"] = events[-1]["result"]["attempt_id"]
        self.assertEqual(self.queue(events + [duplicate]), self.queue(events))

    def test_source_attempts_share_one_group_but_plans_and_questions_are_isolated(self):
        events = self.passes()[:2]
        events[1]["source_attempt_id"] = 200
        events += [session(3, plan_id=11), session(4, question_index=3)]
        queue = self.queue(events)
        self.assertEqual(len(queue), 3)
        shared = next(item for item in queue if item["key"] == "10:2")
        self.assertEqual(shared["streak"], 1)
        self.assertEqual(shared["source_attempt_id"], 200)
        self.assertEqual(sum(item["streak"] for item in queue), 1)

    def test_matching_unfinished_review_can_be_resumed(self):
        pending = session(3, completed=None, result=None, purpose="review", due="2026-10-01 16:00:00")
        stale = {**pending, "id": 4, "review_due_at": "2026-09-30 16:00:00"}
        ordinary = {**pending, "id": 5, "purpose": "practice"}
        entry = self.queue([session(1), pending, stale, ordinary])[0]
        self.assertEqual(entry["pending_practice_id"], 3)
        excluded = self.queue([session(1), pending], [{"plan_id": 10, "practice_id": 3, "question_index": 0}])[0]
        self.assertIsNone(excluded["pending_practice_id"])

    def test_invalid_ungradable_future_evidence_is_ignored(self):
        for bad in [session(1, completed="not a date"), session(1, result=None),
                    session(1, result={"answers": [{"gradable": False, "is_correct": True}]}),
                    session(1, result={"answers": [{"gradable": True, "is_correct": None}]}),
                    session(1, result={"answers": "invalid"}), session(1, "2027-01-01 00:00:00")]:
            self.assertEqual(self.queue([bad]), [])
        legacy = session(1)
        del legacy["purpose"]
        del legacy["hint_level"]
        self.assertEqual(self.queue([legacy])[0]["streak"], 0)

    def test_input_order_is_deterministic_and_inputs_are_unchanged(self):
        events = self.passes()
        saved = copy.deepcopy(events)
        self.assertEqual(self.queue(events), self.queue(list(reversed(events))))
        self.assertEqual(events, saved)
        self.assertNotIn("private", str(self.queue(events)))

    def test_default_clock_is_patchable(self):
        with patch("backend.review_schedule.utc_now", return_value=utc("2026-10-01 15:00:00")):
            self.assertFalse(build_review_queue([session(1)], [])[0]["is_due"])


if __name__ == "__main__":
    unittest.main()
