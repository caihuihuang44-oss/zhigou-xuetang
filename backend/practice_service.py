"""Verified rule-based variations and owner-scoped remedial practice."""
import json
import random
import uuid
from contextlib import closing
from datetime import datetime, timedelta, timezone, time
from fastapi import HTTPException
from .database import get_connection
from .quiz_service import grade_question, ensure_review_available
from .question_feedback import list_feedback, project_result
from .practice_guidance import targeted_question
from .review_schedule import build_review_queue


def source_question(conn, student_id, attempt_id, index):
    row = conn.execute('''SELECT a.*,p.result_json AS plan_json FROM quiz_attempts a
        JOIN learning_plans p ON p.id=a.plan_id WHERE a.id=? AND a.student_id=? AND a.practice_id IS NULL''',
        (attempt_id, student_id)).fetchone()
    if not row:
        raise HTTPException(404, '原题记录不存在')
    if conn.execute("SELECT 1 FROM question_feedback WHERE student_id=? AND plan_id=? AND practice_id=0 AND question_index=? AND status='pending'",(student_id,row['plan_id'],index)).fetchone():
        raise HTTPException(409,'该题已标记待核实，暂不安排专项训练')
    answers = json.loads(row['result_json'] or '{}').get('answers', [])
    answer = next((a for a in answers if a.get('question_index') == index), None)
    if not answer or answer.get('is_correct') is not False:
        raise HTTPException(422, '请选择已自动判分的错题')
    quiz = json.loads(row['plan_json']).get('resources', {}).get('quiz', {})
    questions = quiz.get('questions', []) if isinstance(quiz, dict) else quiz
    if not 0 <= index < len(questions):
        raise HTTPException(422, '原题编号无效')
    return row, questions[index], answer


def variant_question(original, seed):
    rng = random.Random(seed)
    point = str(original.get('knowledge_point', ''))
    question = {'type': '选择题', 'knowledge_point': point, 'difficulty': '巩固'}
    if '链表' in point:
        a, b, c = rng.sample(range(10, 90), 3)
        question.update(question=f'单链表中 p 指向值为 {a} 的节点，它的后继为 {b}。将新节点 s（值为 {c}）插入二者之间，应依次执行哪组语句？',
                        options=['s->next = p->next; p->next = s;', 'p->next = s; s->next = p->next;',
                                 's->next = p; p = s;', 'p->next = s->next; s->next = p;'],
                        answer='s->next = p->next; p->next = s;',
                        analysis=f'先让 s 保存原后继 {b}，再让 p 指向 s。最终连接是 {a} → {c} → {b}，否则可能丢失原后继或产生自环。')
        if '删除' in point and '插入' not in point:
            question.update(question=f'单链表 p({a}) → q({b}) → r({c})。删除 q 且保留后续链表，正确的操作顺序是什么？',
                            options=['p->next = q->next; free(q);', 'free(q); p->next = q->next;', 'p = q->next; free(q);', 'q->next = p; free(q);'],
                            answer='p->next = q->next; free(q);',
                            analysis=f'先让 p 越过 q 指向 r，再释放 q，最终保留 {a} → {c}。先释放再访问 q->next 会访问已释放内存。')
    elif '遍历' in point and ('树' in point or '递归' in point):
        labels = rng.sample(list('ABCDEFGHJKLMNPQRSTUVWXYZ'), 5)
        root, left, right, ll, lr = labels
        order = next((value for value in ['前序','中序','后序'] if value in point), None) or rng.choice(['前序', '中序', '后序'])
        tree = {root:(left,right), left:(ll,lr), right:(None,None), ll:(None,None), lr:(None,None)}
        def walk(node):
            if node is None:
                return []
            l, r = tree[node]
            return ([node]+walk(l)+walk(r) if order == '前序' else
                    walk(l)+[node]+walk(r) if order == '中序' else walk(l)+walk(r)+[node])
        correct = ''.join(walk(root))
        options = [correct]
        while len(options) < 4:
            candidate = ''.join(rng.sample(labels, len(labels)))
            if candidate not in options:
                options.append(candidate)
        question.update(question=f'根节点为 {root}，左右孩子为 {left}、{right}；{left} 的左右孩子为 {ll}、{lr}，其他节点均为叶子。{order}遍历序列是什么？',
                        options=options, answer=correct,
                        analysis=f'{order}规则为' + {'前序':'根→左→右','中序':'左→根→右','后序':'左→右→根'}[order] + f'。递归应用后得到 {correct}。')
    elif '冒泡' in point or point == '排序算法':
        values = rng.sample(range(1, 20), 5)
        result = values[:]
        for i in range(len(result)-1):
            if result[i] > result[i+1]:
                result[i],result[i+1] = result[i+1],result[i]
        correct = ', '.join(map(str,result))
        options = [correct]
        while len(options) < 4:
            candidate = ', '.join(map(str,rng.sample(values,len(values))))
            if candidate not in options:
                options.append(candidate)
        question.update(question=f'对 {values} 做升序冒泡排序，从左到右执行完整的第一轮相邻比较后，序列是什么？',
                        options=options, answer=correct, analysis=f'逐对比较并交换逆序元素，第一轮把最大值移到末尾。结果为 {correct}。')
    else:
        return dict(original), '原题复练'
    rng.shuffle(question['options'])
    # Rule-generated answer must be unique and accepted by the same production grader.
    if question['options'].count(question['answer']) != 1 or not grade_question(question, question['answer'], 0)['is_correct']:
        raise HTTPException(500, '变式题校验失败，请稍后重试')
    return question, '规则校验变式'


def public_practice(row):
    item = dict(row)
    question = json.loads(item.pop('question_json'))
    result = json.loads(item.pop('result_json') or 'null')
    if not result:
        question = {k:v for k,v in question.items() if k not in ('answer','analysis')}
    return {**item, 'question':question, 'result':result}


def start_practice(student_id, attempt_id, index, reason):
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        source, question, _ = source_question(conn, student_id, attempt_id, index)
        existing = conn.execute('''SELECT * FROM practice_sessions WHERE student_id=? AND source_attempt_id=?
            AND question_index=? AND purpose='practice' AND result_json IS NULL ORDER BY id DESC LIMIT 1''', (student_id,attempt_id,index)).fetchone()
        if existing:
            return public_practice(existing)
        generated, kind = targeted_question(question, uuid.uuid4().hex, reason, variant_question)
        cursor = conn.execute('''INSERT INTO practice_sessions(student_id,plan_id,source_attempt_id,question_index,reason,kind,question_json)
            VALUES (?,?,?,?,?,?,?)''', (student_id,source['plan_id'],attempt_id,index,reason,kind,json.dumps(generated,ensure_ascii=False)))
        return public_practice(conn.execute('SELECT * FROM practice_sessions WHERE id=?',(cursor.lastrowid,)).fetchone())


def record_practice_hint(student_id, practice_id, level):
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT * FROM practice_sessions WHERE id=? AND student_id=?',(practice_id,student_id)).fetchone()
        if not row:
            raise HTTPException(404,'练习记录不存在')
        if row['result_json']:
            raise HTTPException(409,'本次练习已提交，请刷新后查看解析')
        ensure_review_available(conn,student_id,row)
        used = max(row['hint_level'], level)
        conn.execute('UPDATE practice_sessions SET hint_level=? WHERE id=?',(used,practice_id))
        return {'hint_level':used}


def start_review(student_id, plan_id, index):
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        sessions = [public_practice(row) for row in conn.execute('SELECT * FROM practice_sessions WHERE student_id=?',(student_id,))]
        feedback = [dict(row) for row in conn.execute("SELECT * FROM question_feedback WHERE student_id=? AND status='pending'",(student_id,))]
        review = next((item for item in build_review_queue(sessions,feedback) if item['plan_id']==plan_id and item['question_index']==index),None)
        if not review:
            raise HTTPException(404,'复习安排不存在')
        if review['suspended']:
            raise HTTPException(409,'原题待核实，间隔复习暂时暂停')
        if not review['is_due']:
            raise HTTPException(409,'尚未到复习时间，可先完成其他学习任务')
        if review['pending_practice_id']:
            return public_practice(conn.execute('SELECT * FROM practice_sessions WHERE id=? AND student_id=?',(review['pending_practice_id'],student_id)).fetchone())
        source, original, _ = source_question(conn,student_id,review['source_attempt_id'],index)
        question, kind = targeted_question(original,uuid.uuid4().hex,'不确定',variant_question)
        cursor = conn.execute('''INSERT INTO practice_sessions(student_id,plan_id,source_attempt_id,question_index,reason,kind,question_json,purpose,review_due_at)
            VALUES (?,?,?,?,?,?,?,'review',?)''',(student_id,plan_id,source['id'],index,review['reason'],kind,json.dumps(question,ensure_ascii=False),review['due_at']))
        return public_practice(conn.execute('SELECT * FROM practice_sessions WHERE id=?',(cursor.lastrowid,)).fetchone())


def defer_practice(student_id, practice_id):
    local_zone = timezone(timedelta(hours=8))
    tomorrow = datetime.now(local_zone).date()+timedelta(days=1)
    due = datetime.combine(tomorrow,time.min,tzinfo=local_zone).astimezone(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        session = conn.execute('SELECT purpose FROM practice_sessions WHERE id=? AND student_id=? AND result_json IS NULL',
                               (practice_id,student_id)).fetchone()
        if not session:
            raise HTTPException(404,'待复习任务不存在或已完成')
        if session['purpose']=='review':
            raise HTTPException(409,'间隔复习会保留在到期列表中，完成后自动安排下一次时间')
        updated = conn.execute('UPDATE practice_sessions SET due_at=? WHERE id=? AND student_id=? AND result_json IS NULL',
                               (due,practice_id,student_id))
        if not updated.rowcount:
            raise HTTPException(404,'待复习任务不存在或已完成')
    return {'due_at':due}


def current_course_profile(student_id):
    """Latest plan's course profile (with its id); ``None`` means the built-in course."""
    try:
        from .course_pack.storage import load_profile as load_course_profile
        from .plan_service import list_learning_plans
        plans = list_learning_plans(student_id)
        course_id = plans[0].get('course_id') if plans else None
        if not course_id:
            return None
        profile = load_course_profile(course_id)
        return {**profile, 'course_id': course_id} if isinstance(profile, dict) else None
    except Exception:
        return None


def learning_hub(student_id):
    feedback=list_feedback(student_id)
    with closing(get_connection()) as conn:
        sessions = [public_practice(row) for row in conn.execute('SELECT * FROM practice_sessions WHERE student_id=? ORDER BY id DESC', (student_id,))]
        attempts = conn.execute('SELECT * FROM quiz_attempts WHERE student_id=? AND practice_id IS NULL AND result_json IS NOT NULL ORDER BY id DESC',(student_id,)).fetchall()
        for session in sessions:
            if session['result']:
                session['result']=project_result(session['result'],session['plan_id'],session['id'],feedback)
        wrong, seen = [], set()
        for row in attempts:
            for answer in project_result(json.loads(row['result_json']),row['plan_id'],None,feedback).get('answers',[]):
                key = (row['plan_id'],answer['question_index'])
                if key in seen:
                    continue
                seen.add(key)
                if answer.get('is_correct') is not False:
                    continue
                _, question, _ = source_question(conn,student_id,row['id'],answer['question_index'])
                related = next((s for s in sessions if s['purpose']=='practice' and s['source_attempt_id']==row['id'] and s['question_index']==answer['question_index']),None)
                wrong.append({'attempt_id':row['id'],'plan_id':row['plan_id'],'index':answer['question_index'],
                              'question':question,'answer':answer,'practice':related})
    from .daily_learning import daily_learning
    hub = {'wrong':wrong,'sessions':sessions,'question_feedback':feedback,
           'review_queue':build_review_queue(sessions,feedback)}
    hub['today'] = daily_learning(student_id,hub,course=current_course_profile(student_id))
    return hub
