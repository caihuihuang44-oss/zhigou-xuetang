"""Grade stored questions and commit each submission in one transaction."""
import hashlib
import json
import re
import sqlite3
import unicodedata
from contextlib import closing

from fastapi import HTTPException
from .database import get_connection
from .programming_questions import is_programming_question


def normalized(value):
    return unicodedata.normalize("NFKC", str(value)).strip()


BOOLEAN_TYPES = {"true_false", "true/false", "boolean", "judgment", "judge", "判断", "判断题"}


def strip_option_label(value):
    return re.sub(r"^[A-Za-z][.、:：)\s]+", "", normalized(value)).strip()


def option_index(value, options, boolean_aliases=False):
    text = normalized(value)
    # Prefer an exact option match before interpreting a single letter as a label.
    matches = [i for i, option in enumerate(options) if normalized(option) == text]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        return None
    letter = re.fullmatch(r"([A-Za-z])[.、:：)]?", text)
    if letter:
        index = ord(letter[1].upper()) - ord('A')
        return index if index < len(options) else None
    matches = [i for i, option in enumerate(options) if strip_option_label(option) == strip_option_label(text)]
    if not matches and boolean_aliases:
        meaning = boolean_answer(text)
        if meaning is not None:
            matches = [i for i, option in enumerate(options) if boolean_answer(strip_option_label(option)) is meaning]
    return matches[0] if len(matches) == 1 else None


def boolean_answer(value):
    text = normalized(value).casefold()
    if text in {"true", "正确", "对", "是", "√", "1"}:
        return True
    if text in {"false", "错误", "错", "否", "×", "0"}:
        return False
    return None


def grade_question(question, answer, index):
    kind = normalized(question.get("type", "")).casefold()
    expected = question.get("answer", "")
    options = question.get("options") or []
    correct = None
    correct_option = None
    manual = is_programming_question(question) or any(word in kind for word in ("program", "code", "编程", "简答", "short", "essay", "多选", "multiple_select"))
    if not manual and isinstance(expected, (str, bool, int, float)) and normalized(expected):
        if isinstance(options, list) and options and all(isinstance(x, str) for x in options):
            clean_options = [strip_option_label(option) for option in options]
            # Identical option contents make a single-choice question ambiguous.
            if len(set(clean_options)) == len(clean_options):
                correct_option = option_index(expected, options, kind in BOOLEAN_TYPES)
            if correct_option is not None:
                correct = bool(normalized(answer)) and option_index(answer, options, kind in BOOLEAN_TYPES) == correct_option
        elif kind in BOOLEAN_TYPES:
            target = boolean_answer(expected)
            if target is not None:
                correct = boolean_answer(answer) is target
        elif kind in {"fill", "fill_blank", "fill_in_blank", "fill_in_the_blank", "blank", "填空", "填空题"}:
            # Conservative exact matching: do not ignore code case or accept substrings.
            correct = bool(normalized(answer)) and normalized(answer) == normalized(expected)
    return {
        "question_index": index, "question": str(question.get("question") or question.get("title") or f"第 {index + 1} 题"),
        "student_answer": answer, "correct_answer": str(expected),
        "gradable": correct is not None, "is_correct": correct,
        "correct_option_index": correct_option,
        "knowledge_point": str(question.get("knowledge_point") or "未标注知识点"),
    }


def ensure_review_available(conn, student_id, practice):
    if practice['purpose'] != 'review':
        return
    from .review_schedule import build_review_queue
    sessions = [{**dict(row), 'question':json.loads(row['question_json']),
                 'result':json.loads(row['result_json'] or 'null')}
                for row in conn.execute('SELECT * FROM practice_sessions WHERE student_id=?',(student_id,))]
    feedback = [dict(row) for row in conn.execute("SELECT * FROM question_feedback WHERE student_id=? AND status='pending'",(student_id,))]
    if any(item['practice_id']==practice['id'] for item in feedback):
        raise HTTPException(409,'本题待核实，请先处理反馈后再继续复习')
    review = next((item for item in build_review_queue(sessions,feedback)
                   if item['plan_id']==practice['plan_id'] and item['question_index']==practice['question_index']),None)
    if not review or review['suspended'] or not review['is_due'] or review['due_at']!=practice['review_due_at']:
        raise HTTPException(409,'复习已暂停或排期已更新，请从间隔复习列表重新进入')


def submit_quiz_atomic(student_id, plan_id, submission_key, answers, practice_id=None):
    supplied = {item.question_index: item.answer for item in answers}
    if len(supplied) != len(answers):
        raise HTTPException(422, "不能重复提交同一道题")
    fingerprint = hashlib.sha256(json.dumps([plan_id, sorted(supplied.items())] + ([practice_id] if practice_id is not None else []), ensure_ascii=False).encode()).hexdigest()
    with closing(get_connection()) as conn, conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute(
            "SELECT request_hash, result_json FROM quiz_attempts WHERE student_id=? AND submission_key=?",
            (student_id, submission_key),
        ).fetchone()
        if existing:
            if existing['request_hash'] != fingerprint:
                raise HTTPException(409, "该提交编号已用于另一份答案，请开始新一轮练习")
            return json.loads(existing['result_json'])
        try:
            plan = conn.execute(
                "SELECT result_json, course_id FROM learning_plans WHERE id=? AND student_id=?",
                (plan_id, student_id)).fetchone()
        except sqlite3.OperationalError:
            # 旧库尚未执行课程包迁移时没有 course_id 列。
            plan = conn.execute(
                "SELECT result_json, NULL AS course_id FROM learning_plans"
                " WHERE id=? AND student_id=?", (plan_id, student_id)).fetchone()
        if plan is None:
            raise HTTPException(404, "学习方案不存在")
        course_id = plan['course_id'] if 'course_id' in plan.keys() else None
        quiz = json.loads(plan['result_json']).get('resources', {}).get('quiz', {})
        questions = quiz.get('questions', []) if isinstance(quiz, dict) else quiz
        if practice_id is not None:
            practice = conn.execute('SELECT * FROM practice_sessions WHERE id=? AND student_id=? AND plan_id=?',
                                    (practice_id,student_id,plan_id)).fetchone()
            if not practice:
                raise HTTPException(404, '专项练习不存在')
            if practice['result_json']:
                raise HTTPException(409, '本次专项练习已经提交，请查看已保存结果')
            ensure_review_available(conn,student_id,practice)
            questions = [json.loads(practice['question_json'])]
        if not isinstance(questions, list) or not questions or not all(isinstance(q, dict) for q in questions):
            raise HTTPException(422, "当前方案没有有效题库，请重新生成方案")
        if any(index >= len(questions) or index < 0 for index in supplied):
            raise HTTPException(422, "题目编号不属于当前方案")
        graded = [grade_question(q, supplied.get(i, ''), i) for i, q in enumerate(questions)]
        total = sum(q['gradable'] for q in graded)
        score = sum(q['is_correct'] is True for q in graded)
        percent = round(score * 100 / total) if total else None
        wrong = list(dict.fromkeys(q['knowledge_point'] for q in graded if q['is_correct'] is False))
        cursor = conn.execute(
            """INSERT INTO quiz_attempts(student_id, knowledge_point, score, total_score, plan_id, submission_key, request_hash)
               VALUES (?,?,?,?,?,?,?)""", (student_id, '、'.join(wrong) or '综合练习', score, total, plan_id, submission_key, fingerprint))
        attempt_id = cursor.lastrowid
        if practice_id is not None:
            conn.execute('UPDATE quiz_attempts SET practice_id=? WHERE id=?',(practice_id,attempt_id))
        for q in graded:
            conn.execute("""INSERT INTO quiz_answers(attempt_id,student_id,question,student_answer,correct_answer,is_correct)
                            VALUES (?,?,?,?,?,?)""",
                         (attempt_id, student_id, q['question'], q['student_answer'], q['correct_answer'], q['is_correct']))
        course_id = int(course_id) if course_id else None
        if course_id:
            try:
                row = conn.execute(
                    'SELECT profile_json FROM student_course_profile'
                    ' WHERE student_id=? AND course_id=?',
                    (student_id, course_id)).fetchone()
            except sqlite3.OperationalError:
                # 旧库没有按课程隔离的画像表时退回内置画像，提交不能被阻断。
                course_id = None
        if not course_id:
            row = conn.execute("SELECT profile_json FROM student_profile WHERE student_id=?",
                               (student_id,)).fetchone()
        profile = json.loads(row['profile_json']) if row else {}
        previous = profile.get('weak_points', [])
        previous = previous if isinstance(previous, list) else [str(previous)]
        profile['weak_points'] = list(dict.fromkeys(previous + wrong))
        profile['latest_assessment'] = {'score_percent': percent, 'wrong_points': wrong, 'attempt_id': attempt_id,
                                        'pending_review': len(graded) - total}
        profile_json = json.dumps(profile, ensure_ascii=False)
        if course_id:
            conn.execute("""INSERT INTO student_course_profile(student_id,course_id,profile_json)
                           VALUES (?,?,?)
                           ON CONFLICT(student_id,course_id) DO UPDATE SET
                           profile_json=excluded.profile_json,update_time=CURRENT_TIMESTAMP""",
                         (student_id, course_id, profile_json))
        else:
            conn.execute("""INSERT INTO student_profile(student_id,profile_json) VALUES (?,?)
                           ON CONFLICT(student_id) DO UPDATE SET profile_json=excluded.profile_json,update_time=CURRENT_TIMESTAMP""",
                         (student_id, profile_json))
        if not total:
            path = '本次题目需要人工核验，请对照参考答案复盘，不计入自动评分。'
        elif wrong:
            path = '优先复习：' + '、'.join(wrong) + '。完成讲解复盘后重做错题。'
        else:
            path = '本次可自动判分题目全部正确，请继续完成实践任务。'
        conn.execute("INSERT INTO learning_tasks(student_id,title,description) VALUES (?,?,?)",
                     (student_id, '练习后自适应学习路径', path))
        result = {'code':200, 'attempt_id':attempt_id, 'score':score, 'total_score':total,
                  'score_percent':percent, 'answers':graded, 'wrong_points':wrong, 'profile':profile, 'path':path}
        if practice_id is not None:
            result['practice_id'] = practice_id
            result['purpose'] = practice['purpose']
            result['hint_level'] = practice['hint_level']
            result['training_mode'] = questions[0].get('training',{}).get('mode')
            conn.execute('UPDATE practice_sessions SET result_json=?,completed_at=CURRENT_TIMESTAMP WHERE id=?',
                         (json.dumps(result,ensure_ascii=False),practice_id))
        conn.execute("UPDATE quiz_attempts SET result_json=? WHERE id=?", (json.dumps(result, ensure_ascii=False), attempt_id))
        return result
