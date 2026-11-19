"""Save coding exercises independently; optional AI feedback never executes code or awards grades."""
import hashlib
import json
import re
from contextlib import closing, contextmanager
from threading import Lock, BoundedSemaphore

from fastapi import HTTPException
from .database import get_connection
from .programming_questions import builtin_questions, staged_questions, is_programming_question, normalize_programming_question
from .programming_review import parse_review, stored_review_details, review_markdown, REVIEW_INSTRUCTIONS

_active = set()
_guard = Lock()
_capacity = BoundedSemaphore(2)


def _plan_source(question_id):
    match = re.fullmatch(r'plan:([1-9]\d*):(0|[1-9]\d{0,2})', question_id)
    if match and int(match[1])<=9223372036854775807 and int(match[2])<200:
        return int(match[1]), int(match[2])
    return None


def _pending(conn, student_id, question_id):
    source = _plan_source(question_id)
    return bool(source and conn.execute("""SELECT 1 FROM question_feedback WHERE student_id=?
        AND plan_id=? AND question_index=? AND practice_id=0 AND status='pending'""",
        (student_id, *source)).fetchone())


def _plan_questions(conn, student_id, plan_id):
    if not 0<plan_id<=9223372036854775807:
        raise HTTPException(404, '学习方案不存在')
    row = conn.execute('SELECT result_json FROM learning_plans WHERE id=? AND student_id=?', (plan_id,student_id)).fetchone()
    if row is None:
        raise HTTPException(404, '学习方案不存在')
    quiz = json.loads(row['result_json']).get('resources',{}).get('quiz',{})
    questions = quiz.get('questions',[]) if isinstance(quiz,dict) else quiz
    return questions[:200] if isinstance(questions,list) else []


def _question(conn, student_id, question_id, allow_pending=False):
    question = next((q for q in builtin_questions()+staged_questions() if q['id']==question_id), None)
    if question is None:
        source = _plan_source(question_id)
        if source:
            plan_id, index = source
            questions = _plan_questions(conn,student_id,plan_id)
            if index < len(questions) and is_programming_question(questions[index]):
                question = normalize_programming_question(questions[index],question_id)
    if question is None:
        raise HTTPException(404,'编程题不存在')
    if not allow_pending and _pending(conn,student_id,question_id):
        raise HTTPException(409,'原题正在核实，请核实并撤回反馈后继续编程练习')
    return question


def _public_question(question, pending=False):
    return {**{k:v for k,v in question.items() if k not in ('answer','analysis')}, 'feedback_pending':pending}


def programming_questions(student_id, plan_id=None):
    with closing(get_connection()) as conn:
        questions = []
        if plan_id is not None:
            questions = [normalize_programming_question(q,f'plan:{plan_id}:{index}')
                         for index,q in enumerate(_plan_questions(conn,student_id,plan_id)) if is_programming_question(q)]
        questions += builtin_questions()+staged_questions()
        counts = {row['question_id']:row['count'] for row in conn.execute(
            'SELECT question_id,count(*) AS count FROM programming_attempts WHERE student_id=? GROUP BY question_id',(student_id,))}
        return [{**_public_question(q,_pending(conn,student_id,q['id'])), 'submission_count':counts.get(q['id'],0)} for q in questions]


def _attempt(conn, student_id, attempt_id):
    if not 0<attempt_id<=9223372036854775807:
        raise HTTPException(404,'编程作答记录不存在')
    row = conn.execute('SELECT * FROM programming_attempts WHERE id=? AND student_id=?',(attempt_id,student_id)).fetchone()
    if row is None:
        raise HTTPException(404,'编程作答记录不存在')
    return row


def _public_attempt(conn, row):
    question = json.loads(row['question_json'])
    pending = _pending(conn,row['student_id'],row['question_id'])
    version = conn.execute('SELECT count(*) FROM programming_attempts WHERE student_id=? AND question_id=? AND id<=?',
                           (row['student_id'],row['question_id'],row['id'])).fetchone()[0]
    return {'id':row['id'], 'question_id':row['question_id'], 'submission_id':row['submission_key'], 'version':version,
            'code':row['code'], 'created_at':row['created_at'], 'question':_public_question(question,pending),
            'reference_answer':question.get('answer',''), 'analysis':question.get('analysis',''),
            'review':row['review'], 'review_details':stored_review_details(row['review_json']),
            'reviewed_at':row['reviewed_at'], 'feedback_pending':pending}


def programming_attempts(student_id):
    with closing(get_connection()) as conn:
        return [_public_attempt(conn,row) for row in conn.execute(
            'SELECT * FROM programming_attempts WHERE student_id=? ORDER BY id DESC LIMIT 50',(student_id,))]


def programming_history(student_id, question_id, before_id=None, page_size=10):
    """Keyset pagination keeps older versions reachable while new submissions arrive."""
    with closing(get_connection()) as conn:
        conn.execute('BEGIN')
        total = conn.execute('SELECT count(*) FROM programming_attempts WHERE student_id=? AND question_id=?',
                             (student_id,question_id)).fetchone()[0]
        # A saved snapshot remains readable even if the source question is later changed.
        if not total:
            _question(conn,student_id,question_id,allow_pending=True)
        cursor_clause = ' AND id<?' if before_id is not None else ''
        args = [student_id,question_id] + ([before_id] if before_id is not None else []) + [page_size+1]
        rows = conn.execute('SELECT * FROM programming_attempts WHERE student_id=? AND question_id=?'+
                            cursor_clause+' ORDER BY id DESC LIMIT ?',args).fetchall()
        has_more = len(rows)>page_size
        page = rows[:page_size]
        return {'question_id':question_id, 'attempts':[_public_attempt(conn,row) for row in page],
                'total':total, 'has_more':has_more, 'next_before_id':page[-1]['id'] if has_more else None}


def programming_attempt(student_id, attempt_id):
    with closing(get_connection()) as conn:
        return _public_attempt(conn,_attempt(conn,student_id,attempt_id))


def submit_programming(student_id, question_id, code, submission_id):
    fingerprint = hashlib.sha256(json.dumps([question_id,code],ensure_ascii=False).encode('utf-8')).hexdigest()
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        cached = conn.execute('SELECT * FROM programming_attempts WHERE student_id=? AND submission_key=?',
                              (student_id,submission_id)).fetchone()
        if cached:
            if cached['request_hash']!=fingerprint:
                raise HTTPException(409,'该提交编号已用于其他代码，请恢复原提交或开始新的作答')
            return _public_attempt(conn,cached)
        question = _question(conn,student_id,question_id)
        attempt_id = conn.execute('''INSERT INTO programming_attempts
            (student_id,question_id,submission_key,request_hash,code,question_json) VALUES (?,?,?,?,?,?)''',
            (student_id,question_id,submission_id,fingerprint,code,json.dumps(question,ensure_ascii=False))).lastrowid
        return _public_attempt(conn,_attempt(conn,student_id,attempt_id))


def call_review_model(prompt):
    from .llm import call_llm
    return call_llm(prompt)


def _review_base(conn, student_id, question_id, attempt_id):
    for row in conn.execute('''SELECT * FROM programming_attempts WHERE student_id=? AND question_id=?
            AND id<? AND review_json IS NOT NULL ORDER BY id DESC''', (student_id,question_id,attempt_id)):
        details = stored_review_details(row['review_json'])
        if details is not None:
            version = conn.execute('''SELECT count(*) FROM programming_attempts
                WHERE student_id=? AND question_id=? AND id<=?''', (student_id,question_id,row['id'])).fetchone()[0]
            return {'id':row['id'], 'version':version, 'code':row['code'], 'review_details':details}
    return None


@contextmanager
def _review_slot(student_id, attempt_id):
    key=(str(student_id),attempt_id)
    with _guard:
        if key in _active:
            raise HTTPException(409,'这份代码正在评阅，请稍后刷新或重试')
        if not _capacity.acquire(blocking=False):
            raise HTTPException(429,'代码评阅较多，请稍后再试')
        _active.add(key)
    try:
        yield
    finally:
        with _guard:
            _active.discard(key)
        _capacity.release()


def review_programming(student_id, attempt_id):
    with _review_slot(student_id,attempt_id):
        with closing(get_connection()) as conn:
            row = _attempt(conn,student_id,attempt_id)
            _question(conn,student_id,row['question_id'])
            if row['review']:
                return _public_attempt(conn,row)
            question = json.loads(row['question_json'])
            code = row['code']
            base = _review_base(conn,student_id,row['question_id'],attempt_id)
        material = {'题目':question['question'], '语言':question['language'],
                    '要求':question['requirements'], '示例':question['examples'],
                    '参考实现（可能有误，需要独立核对）':question['answer'], '学生代码':code}
        if base:
            material['前版评阅'] = {'attempt_id':base['id'], 'version':base['version'],
                                  '学生代码':base['code'], 'issues':base['review_details']['issues']}
        prompt = REVIEW_INSTRUCTIONS + json.dumps(material,ensure_ascii=False)
        try:
            raw_review = call_review_model(prompt)
            if not isinstance(raw_review,str) or not raw_review.strip():
                raise ValueError('Empty code review')
            details = parse_review(raw_review,code,base)
            review = review_markdown(details) if details is not None else raw_review.strip()[:18000]
        except Exception:
            raise HTTPException(503,'AI 评阅暂时不可用，代码已保存，可稍后重试') from None
        with closing(get_connection()) as conn, conn:
            conn.execute('BEGIN IMMEDIATE')
            row = _attempt(conn,student_id,attempt_id)
            _question(conn,student_id,row['question_id'])
            if not row['review']:
                conn.execute('''UPDATE programming_attempts SET review=?,review_json=?,reviewed_at=CURRENT_TIMESTAMP
                    WHERE id=? AND student_id=?''',
                    (review,json.dumps(details,ensure_ascii=False) if details is not None else None,attempt_id,student_id))
            return _public_attempt(conn,_attempt(conn,student_id,attempt_id))
