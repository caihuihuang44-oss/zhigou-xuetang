"""Reconstruct a review schedule from saved, server-graded practice evidence.

The 1/3/7/14 day intervals are a product scheduling rule, not a validated memory
model. Dates are Beijing calendar dates and stored timestamps are UTC. A correct
answer with hints can establish the initial practice correction, but a hinted
review never counts as independent retention: it resets the streak and schedules
the next day. Disputed session evidence is omitted and can be restored simply by
withdrawing the feedback; there is no separate mutable progress counter.
"""

from datetime import datetime, time, timedelta, timezone


BEIJING = timezone(timedelta(hours=8))
TIMESTAMP_FORMAT = "%Y-%m-%d %H:%M:%S"
REVIEW_INTERVALS = (3, 7, 14)


def utc_now():
    """The clock used by the scheduler (replaceable in integration tests)."""
    return datetime.now(timezone.utc)


def _timestamp(value):
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if not isinstance(value, datetime):
        return None
    try:
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _next_due(completed_at, days):
    try:
        day = completed_at.astimezone(BEIJING).date() + timedelta(days=days)
        return datetime.combine(day, time.min, BEIJING).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _identity(value):
    # SQLite identifiers may also arrive as JSON strings in pure-function callers.
    return str(value) if value is not None else None


def _group_key(session):
    plan_id, index = session.get("plan_id"), session.get("question_index")
    if plan_id is None or not isinstance(index, int) or isinstance(index, bool) or index < 0:
        return None
    return _identity(plan_id), index


def _result(session):
    result = session.get("result")
    return result if isinstance(result, dict) else {}


def _purpose(session):
    return session.get("purpose") or _result(session).get("purpose") or "practice"


def _event_order(session):
    """Use database IDs to make same-second evidence independent of input order."""
    try:
        return int(session.get("id", 0)), str(session.get("id", ""))
    except (ValueError, TypeError):
        return 0, str(session.get("id", ""))


def build_review_queue(sessions, feedback, now=None):
    """Return one queue item per (plan_id, original question_index).

    Callers supply owner-scoped, saved sessions and pending feedback. Only a
    correct, gradable ordinary practice starts a schedule. Subsequently, only
    independent reviews for the exact currently due slot can extend the interval.
    Early or ordinary correct work leaves that slot unchanged. Any later valid
    incorrect attempt resets it. Unfinished matching reviews can be resumed via
    ``pending_practice_id``. No answer text is exported by this projection.
    """
    current_time = _timestamp(utc_now() if now is None else now)
    if current_time is None:
        raise ValueError("now must be a valid datetime")

    suspended_groups, excluded_sessions = set(), set()
    for report in feedback or []:
        if not isinstance(report, dict) or report.get("status", "pending") != "pending":
            continue
        plan = _identity(report.get("plan_id"))
        practice_id = report.get("practice_id")
        if practice_id in (None, 0, "0"):
            suspended_groups.add((plan, report.get("question_index")))
        else:
            excluded_sessions.add((plan, _identity(practice_id)))

    groups = {}
    for session in sessions or []:
        if not isinstance(session, dict):
            continue
        key = _group_key(session)
        if key is not None:
            groups.setdefault(key, []).append(session)

    queue = []
    for key, group in groups.items():
        events = []
        for session in group:
            if (key[0], _identity(session.get("id"))) in excluded_sessions:
                continue
            result = _result(session)
            answers = result.get("answers")
            if not isinstance(answers, list) or not answers or not isinstance(answers[0], dict):
                continue
            answer = answers[0]
            if answer.get("gradable") is not True or not isinstance(answer.get("is_correct"), bool):
                continue
            completed = _timestamp(session.get("completed_at"))
            if completed is None or completed > current_time or _purpose(session) not in ("practice", "review"):
                continue
            events.append((completed, _event_order(session), session, answer))
        events.sort(key=lambda event: (event[0], event[1]))

        due, streak, evidence = None, 0, None
        last_attempt_id = None
        seen_attempts = set()
        for completed, _, session, answer in events:
            result = _result(session)
            attempt_id = result.get("attempt_id", answer.get("attempt_id"))
            identity = ("attempt", _identity(attempt_id)) if attempt_id is not None else ("session", _identity(session.get("id")))
            if identity in seen_attempts:
                continue
            seen_attempts.add(identity)
            correct = answer["is_correct"]
            if due is None:
                if not correct or _purpose(session) != "practice":
                    continue
                candidate_due = _next_due(completed, 1)
            elif not correct:
                candidate_due = _next_due(completed, 1)
                streak = 0
            elif (_purpose(session) == "review"
                  and _timestamp(session.get("review_due_at")) == due
                  and completed >= due):
                hint_level = session.get("hint_level", result.get("hint_level", 0))
                if hint_level == 0:
                    streak += 1
                    candidate_due = _next_due(completed, REVIEW_INTERVALS[min(streak, 3) - 1])
                else:
                    streak = 0
                    candidate_due = _next_due(completed, 1)
            else:
                continue
            if candidate_due is None:
                continue
            due, evidence, last_attempt_id = candidate_due, session, attempt_id

        if evidence is None:
            continue
        suspended = key in suspended_groups
        pending = [session for session in group
                   if not session.get("result") and not session.get("completed_at")
                   and _purpose(session) == "review"
                   and _timestamp(session.get("review_due_at")) == due
                   and (key[0], _identity(session.get("id"))) not in excluded_sessions]
        pending.sort(key=_event_order, reverse=True)
        question = evidence.get("question")
        question = question if isinstance(question, dict) else {}
        status = ("待核实" if suspended else
                  "间隔复习连续通过" if streak >= 3 else "待间隔复习")
        queue.append({
            "key": f"{key[0]}:{key[1]}",
            "plan_id": evidence["plan_id"],
            "question_index": key[1],
            "source_attempt_id": evidence.get("source_attempt_id"),
            "knowledge_point": question.get("knowledge_point", ""),
            "reason": evidence.get("reason", ""),
            "due_at": due.strftime(TIMESTAMP_FORMAT),
            "streak": streak,
            "status": status,
            "is_due": not suspended and current_time >= due,
            "suspended": suspended,
            "last_attempt_id": last_attempt_id,
            "pending_practice_id": pending[0].get("id") if pending else None,
        })
    return sorted(queue, key=lambda item: (item["suspended"], not item["is_due"], item["due_at"], item["key"]))
