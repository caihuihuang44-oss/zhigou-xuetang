"""Course-scoped projections for a student's saved learning history.

``None`` means "the built-in data-structures course" when it comes from
``learning_plans.course_id``. At the API boundary the special value ``0`` is
used instead, so a client can ask for the built-in course explicitly while an
omitted parameter still returns every course (legacy behaviour).
"""

BUILTIN_COURSE_ID = 0
BUILTIN_COURSE_NAME = "数据结构"


def plan_course_map(plans):
    """Map plan id -> course id; ``None`` identifies the built-in course."""
    return {
        plan["id"]: plan.get("course_id")
        for plan in plans or []
        if isinstance(plan, dict) and plan.get("id") is not None
    }


def filter_plans(plans, course_id):
    """Keep the plans that belong to ``course_id``; ``None`` keeps everything."""
    if course_id is None:
        return list(plans or [])
    return [
        plan for plan in plans or []
        if (plan.get("course_id") or BUILTIN_COURSE_ID) == course_id
    ]


def record_in_scope(item, plan_courses, course_id):
    """Whether a plan-bound record belongs to the requested course."""
    if course_id is None:
        return True
    if not isinstance(item, dict):
        return False
    if "course_id" in item:
        return (item.get("course_id") or BUILTIN_COURSE_ID) == course_id
    return (plan_courses.get(item.get("plan_id")) or BUILTIN_COURSE_ID) == course_id


def attach_course_id(rows, plan_courses):
    """Copy records and expose the owning course (``None`` = built-in)."""
    output = []
    for row in rows or []:
        item = dict(row)
        item["course_id"] = plan_courses.get(item.get("plan_id"))
        output.append(item)
    return output


def scoped_records(rows, plan_courses, course_id):
    """Attach the owning course to each record and apply the scope."""
    return [
        item for item in attach_course_id(rows, plan_courses)
        if record_in_scope(item, plan_courses, course_id)
    ]


def course_meta(student_id, course_id):
    """Public metadata for the current or requested course."""
    if not course_id:
        return {"id": BUILTIN_COURSE_ID, "name": BUILTIN_COURSE_NAME, "builtin": True}
    try:
        from .course_pack.storage import get_course
        course = get_course(student_id, course_id) or {}
    except Exception:
        course = {}
    return {
        "id": int(course_id),
        "name": course.get("name") or f"课程 #{course_id}",
        "builtin": False,
        "profile_source": course.get("profile_source"),
        "chunk_count": course.get("chunk_count") or 0,
    }


def course_portrait(course_id):
    """The uploaded textbook's generated course portrait, if any."""
    if not course_id:
        return None
    try:
        from .course_pack.storage import load_profile as load_course_profile
        profile = load_course_profile(course_id)
    except Exception:
        return None
    return profile if isinstance(profile, dict) and profile else None


def course_filters(student_id, plans):
    """Courses that appear in the saved plans, built-in first, with counts."""
    counts = {}
    for plan in plans or []:
        key = plan.get("course_id") or BUILTIN_COURSE_ID
        counts[key] = counts.get(key, 0) + 1
    options = []
    if BUILTIN_COURSE_ID in counts:
        options.append({
            **course_meta(student_id, BUILTIN_COURSE_ID),
            "plan_count": counts.pop(BUILTIN_COURSE_ID),
        })
    for course_id in sorted(counts):
        options.append({
            **course_meta(student_id, course_id),
            "plan_count": counts[course_id],
        })
    return options
