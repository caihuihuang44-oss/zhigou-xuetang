"""Stable daily tasks, with completion grounded in saved learning activity."""
import json
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from fastapi import HTTPException
from .database import get_connection
from .animation_trace import recommended_topic
from .programming_questions import builtin_questions, is_programming_question, normalize_programming_question


def today_key():
    return datetime.now(timezone(timedelta(hours=8))).date().isoformat()


def review_task(item, baseline):
    return {'id':f"review:{item['key']}:{item['due_at']}", 'kind':'review',
            'title':f"间隔复习：{item['knowledge_point']}", 'minutes':6,
            'plan_id':item['plan_id'], 'index':item['question_index'],
            'review_due_at':item['due_at'], 'baseline':baseline, 'done':False}


def _coding_pending(conn, student_id, plan_id, index):
    return conn.execute("""SELECT 1 FROM question_feedback WHERE student_id=? AND plan_id=?
        AND question_index=? AND practice_id=0 AND status='pending'""",
        (student_id, plan_id, index)).fetchone() is not None


def _coding_topic(point):
    """Match supported implementations, without treating every sorting/tree topic alike."""
    if not isinstance(point, str):
        return None
    if '链表' in point and not any(word in point for word in ('双向', '循环', '反转')):
        return 'builtin:list-delete' if '删除' in point and '插入' not in point else 'builtin:list-insert'
    if '后序' in point or ('二叉树遍历' in point and not any(word in point for word in ('前序', '先序', '中序', '层序'))):
        return 'builtin:tree-postorder'
    if '冒泡' in point:
        return 'builtin:bubble-sort'
    return None


def _add_coding_task(conn, student_id, hub, value, course=None):
    """Extend today's saved plan once; never replace existing progress or reuse old code."""
    if value.get('programming_version') == 1:
        return
    if any(task['kind'] == 'programming' for task in value['tasks']):
        value['programming_version'] = 1
        return
    if course is not None and not course.get('supports_programming', True):
        # 课程明确不要求编程练习时，不添加编程任务。
        value['programming_version'] = 1
        return
    latest = conn.execute('SELECT id,result_json FROM learning_plans WHERE student_id=? ORDER BY id DESC LIMIT 1',
                          (student_id,)).fetchone()
    baseline = conn.execute('SELECT COALESCE(MAX(id),0) FROM programming_attempts WHERE student_id=?',
                            (student_id,)).fetchone()[0]
    if latest is None and not baseline:
        return  # Let a new account generate its first plan before adding a second workflow.
    snapshot = json.loads(latest['result_json']) if latest else {}
    points = []
    # Prefer the same source question as today's explanation/review, including older plans.
    for task in value['tasks']:
        if task['kind'] not in ('explain', 'review', 'practice'):
            continue
        row = conn.execute('SELECT result_json FROM learning_plans WHERE id=? AND student_id=?',
                           (task.get('plan_id'), student_id)).fetchone()
        if row:
            quiz = json.loads(row['result_json']).get('resources', {}).get('quiz', {})
            questions = quiz.get('questions', []) if isinstance(quiz, dict) else quiz
            index = task.get('index')
            if isinstance(questions, list) and isinstance(index, int) and 0 <= index < len(questions):
                question = questions[index]
                if isinstance(question, dict):
                    points.append(question.get('knowledge_point', ''))
    points.extend(item.get('answer', {}).get('knowledge_point', '') for item in hub.get('wrong', []))
    weak = snapshot.get('profile', {}).get('weak_points', [])
    points.extend(weak if isinstance(weak, list) else [weak])
    catalog = builtin_questions()
    # 内置题库白名单只属于内置《数据结构》课程；上传课程只用方案自己的编程题。
    matched = None if course is not None else next(
        (identifier for point in points if (identifier := _coding_topic(point))), None)
    question = next((item for item in catalog if item['id'] == matched), None)
    source = {}
    if question is None and latest:
        quiz = snapshot.get('resources', {}).get('quiz', {})
        questions = quiz.get('questions', []) if isinstance(quiz, dict) else quiz
        for index, item in enumerate(questions[:200] if isinstance(questions, list) else []):
            if is_programming_question(item) and not _coding_pending(conn, student_id, latest['id'], index):
                question = normalize_programming_question(item, f"plan:{latest['id']}:{index}")
                source = {'plan_id': latest['id'], 'question_index': index}
                break
    if question is None:
        if course is not None:
            # 上传教材课程只使用本课程方案里的编程题，不注入内置数据结构题库。
            value['programming_version'] = 1
            return
        ordinal = datetime.strptime(value['day'], '%Y-%m-%d').date().toordinal()
        question = catalog[ordinal % len(catalog)]
    value['tasks'].append({**source, 'id': 'programming', 'kind': 'programming',
                           'question_id': question['id'], 'title': f"编程：{question['title']}",
                           'knowledge_point': question['knowledge_point'], 'minutes': 10,
                           'coding_baseline': baseline, 'done': False,
                           'description': '提交保存一版代码即可完成；不作为掌握程度评分。'})
    value['programming_version'] = 1


def daily_learning(student_id, hub, rebuild=False, course=None):
    day = today_key()
    now = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M:%S')
    # 每日任务也只取当前课程方案里的错题/复习项，避免两门课互相串。
    target_course = course.get('course_id') if isinstance(course, dict) else None
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        try:
            plan_rows = conn.execute(
                'SELECT id, course_id FROM learning_plans WHERE student_id=?',
                (student_id,)).fetchall()
        except sqlite3.OperationalError:
            # 老库还没有 course_id 列时，所有方案都视为内置课程。
            plan_rows = conn.execute(
                'SELECT id, NULL AS course_id FROM learning_plans WHERE student_id=?',
                (student_id,)).fetchall()
        plan_courses = {row['id']: row['course_id'] for row in plan_rows}
        row = conn.execute('SELECT * FROM daily_learning WHERE student_id=? AND day=?',(student_id,day)).fetchone()
        if row is None or rebuild:
            tasks = []
            eligible = [item for item in hub['wrong'] if not item['practice'] or
                        (not (item['practice']['result'] and item['practice']['result']['score'] > 0)
                         and (not item['practice']['due_at'] or item['practice']['due_at'] <= now))]
            eligible = [item for item in eligible
                        if plan_courses.get(item.get('plan_id')) == target_course]
            if eligible:
                item = eligible[0]
                point = item['answer']['knowledge_point']
                source = {'attempt_id':item['attempt_id'],'index':item['index'],'plan_id':item['plan_id']}
                tasks = [
                    {**source,'id':'explain','kind':'explain','title':f'复盘：{point}','minutes':4},
                    {**source,'id':'practice','kind':'practice','title':'完成一道专项练习','minutes':6}]
                if (course is None or course.get('supports_animation')) and any(
                        word in point for word in ('链表', '树', '递归', '排序')):
                    tasks.insert(1,{**source,'id':'animation','kind':'animation','title':'看动画并预测下一步','minutes':5,
                                    'topic':recommended_topic({'weak_points':point},None)})
            else:
                plan = conn.execute('SELECT id FROM learning_plans WHERE student_id=? ORDER BY id DESC LIMIT 1',(student_id,)).fetchone()
                tasks = [{'id':'quiz','kind':'quiz','title':'完成一轮题库练习，补充学习证据','minutes':10,'plan_id':plan['id']}] if plan else [
                    {'id':'generate','kind':'generate','title':'描述学习目标，生成第一份方案','minutes':5}]
            baseline = conn.execute('SELECT COALESCE(MAX(id),0) FROM quiz_attempts WHERE student_id=?',(student_id,)).fetchone()[0]
            due = [item for item in hub.get('review_queue',[])
                   if item['is_due'] and not item['suspended']
                   and plan_courses.get(item.get('plan_id')) == target_course][:3]
            if due:
                tasks = ([review_task(item,baseline) for item in due] + tasks)[:3]
            for task in tasks:
                task['done'] = False
            prediction_baseline = conn.execute('SELECT COALESCE(MAX(id),0) FROM animation_predictions WHERE student_id=?',(student_id,)).fetchone()[0]
            value = {'day':day,'created_at':now,'baseline':baseline,'prediction_baseline':prediction_baseline,'tasks':tasks}
            conn.execute('''INSERT INTO daily_learning(student_id,day,data_json) VALUES (?,?,?)
                ON CONFLICT(student_id,day) DO UPDATE SET data_json=excluded.data_json''',(student_id,day,json.dumps(value,ensure_ascii=False)))
        else:
            value = json.loads(row['data_json'])
        # Add newly available due reviews without discarding already completed daily work.
        reviews = hub.get('review_queue',[])
        for item in [item for item in reviews
                     if item['is_due'] and not item['suspended']
                     and plan_courses.get(item.get('plan_id')) == target_course][:3]:
            key = f"review:{item['key']}:{item['due_at']}"
            if not any(task['id']==key for task in value['tasks']):
                baseline = conn.execute('SELECT COALESCE(MAX(id),0) FROM quiz_attempts WHERE student_id=?',(student_id,)).fetchone()[0]
                value['tasks'].append(review_task(item,baseline))
        for task in value['tasks']:
            if task['kind']=='review':
                task['done'] = any(s.get('purpose')=='review' and s['plan_id']==task['plan_id'] and
                    s['question_index']==task['index'] and s.get('review_due_at')==task['review_due_at'] and
                    s['result'] and s['result'].get('attempt_id',0)>task['baseline'] for s in hub['sessions'])
        value['tasks'] = [task for task in value['tasks'] if task['kind']!='review' or task['done'] or
                          any(item['plan_id']==task['plan_id'] and item['question_index']==task['index'] and
                              item['due_at']==task['review_due_at'] and item['is_due'] and not item['suspended'] for item in reviews)]
        _add_coding_task(conn, student_id, hub, value, course)
        for task in value['tasks']:
            kind = task['kind']
            # Recheck practice evidence to repair completion saved from older sessions.
            if task['done'] and kind != 'practice':
                continue
            if kind == 'practice':
                pending = next((s for s in hub['sessions'] if s.get('purpose','practice')=='practice' and s['source_attempt_id']==task['attempt_id'] and s['question_index']==task['index'] and not s['result']), None)
                task['deferred_until'] = pending['due_at'] if pending and pending['due_at'] and pending['due_at'] > now else None
                task['done'] = any(s.get('purpose','practice')=='practice' and s['source_attempt_id']==task['attempt_id'] and s['question_index']==task['index']
                                   and s['result'] and s['result'].get('attempt_id',0)>value['baseline'] for s in hub['sessions'])
            elif kind == 'quiz':
                task['done'] = conn.execute('SELECT 1 FROM quiz_attempts WHERE student_id=? AND plan_id=? AND id>? AND practice_id IS NULL',
                                           (student_id,task['plan_id'],value['baseline'])).fetchone() is not None
            elif kind == 'generate':
                task['done'] = conn.execute('SELECT 1 FROM learning_plans WHERE student_id=?',(student_id,)).fetchone() is not None
            elif kind == 'animation':
                task['done'] = conn.execute('SELECT 1 FROM animation_predictions WHERE student_id=? AND topic=? AND id>?',
                                           (student_id,task['topic'],value.get('prediction_baseline',0))).fetchone() is not None
            elif kind == 'programming':
                task['blocked'] = bool(task.get('plan_id') and _coding_pending(
                    conn, student_id, task['plan_id'], task['question_index']))
                task['blocked_reason'] = '原题正在核实，撤回反馈后可继续编程练习。' if task['blocked'] else ''
                if task['blocked']:
                    continue
                saved = conn.execute('''SELECT id FROM programming_attempts
                    WHERE student_id=? AND question_id=? AND id>? ORDER BY id LIMIT 1''',
                    (student_id, task['question_id'], task['coding_baseline'])).fetchone()
                if saved:
                    task['done'] = True
                    task['attempt_id'] = saved['id']
        conn.execute('UPDATE daily_learning SET data_json=? WHERE student_id=? AND day=?', (json.dumps(value,ensure_ascii=False),student_id,day))
        return value


def mark_explanation(student_id):
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        row = conn.execute('SELECT data_json FROM daily_learning WHERE student_id=? AND day=?',(student_id,today_key())).fetchone()
        if not row:
            raise HTTPException(404,'今日任务尚未创建')
        data = json.loads(row['data_json'])
        task = next((task for task in data['tasks'] if task['kind']=='explain'),None)
        if not task:
            raise HTTPException(404,'今日没有讲解复盘任务')
        task['done'] = True
        conn.execute('UPDATE daily_learning SET data_json=? WHERE student_id=? AND day=?',(json.dumps(data,ensure_ascii=False),student_id,today_key()))
        return data
