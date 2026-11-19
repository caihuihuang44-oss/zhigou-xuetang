"""Owner-scoped reports; preserve original grades while excluding disputed evidence."""
import copy
import json
from contextlib import closing
from fastapi import HTTPException
from .database import get_connection


def list_feedback(student_id):
    with closing(get_connection()) as conn:
        return [dict(row) for row in conn.execute('SELECT * FROM question_feedback WHERE student_id=? AND status=?', (student_id,'pending'))]


def save_feedback(student_id, req):
    with closing(get_connection()) as conn, conn:
        plan=conn.execute('SELECT result_json FROM learning_plans WHERE id=? AND student_id=?',(req.plan_id,student_id)).fetchone()
        if not plan:
            raise HTTPException(404,'学习方案不存在')
        if req.practice_id:
            practice=conn.execute('SELECT question_json FROM practice_sessions WHERE id=? AND plan_id=? AND student_id=?',
                                  (req.practice_id,req.plan_id,student_id)).fetchone()
            if not practice:
                raise HTTPException(404,'专项练习不存在')
            questions=[json.loads(practice['question_json'])]
        else:
            quiz=json.loads(plan['result_json']).get('resources',{}).get('quiz',{})
            questions=quiz.get('questions',[]) if isinstance(quiz,dict) else quiz
        if not isinstance(questions,list) or req.question_index>=len(questions):
            raise HTTPException(422,'题目编号无效')
        conn.execute('''INSERT INTO question_feedback(student_id,plan_id,practice_id,question_index,category,note,status)
            VALUES (?,?,?,?,?,?,?) ON CONFLICT(student_id,plan_id,practice_id,question_index) DO UPDATE SET
            category=excluded.category,note=excluded.note,status=excluded.status,updated_at=CURRENT_TIMESTAMP''',
            (student_id,req.plan_id,req.practice_id or 0,req.question_index,req.category,req.note,req.status))
    return {'status':req.status}


def project_result(result, plan_id, practice_id, feedback):
    result=copy.deepcopy(result)
    excluded={r['question_index'] for r in feedback if r['plan_id']==plan_id and r['practice_id']==(practice_id or 0)}
    if not excluded or not isinstance(result,dict) or not isinstance(result.get('answers'),list):
        return result
    for answer in result['answers']:
        if answer.get('question_index') in excluded:
            answer.update(gradable=False,is_correct=None,review_pending=True)
    graded=[a for a in result['answers'] if a.get('gradable') is True and isinstance(a.get('is_correct'),bool)]
    result['score']=sum(a['is_correct'] for a in graded)
    result['total_score']=len(graded)
    result['score_percent']=round(result['score']*100/len(graded)) if graded else None
    result['wrong_points']=list(dict.fromkeys(a['knowledge_point'] for a in graded if not a['is_correct']))
    result['feedback_excluded']=sum(a.get('review_pending') is True for a in result['answers'])
    if isinstance(result.get('profile'),dict):
        result['profile']['latest_assessment'] = {
            'score_percent': result['score_percent'], 'wrong_points': result['wrong_points'],
            'attempt_id': result.get('attempt_id'), 'pending_review': len(result['answers'])-len(graded)}
    result['path'] = ('优先复习：'+'、'.join(result['wrong_points'])+'。' if result['wrong_points'] else '') + '待核实题目暂不计分，请先核实题干和参考答案。'
    return result


def project_history(rows, feedback):
    output=[]
    for row in rows:
        item=dict(row)
        if item.get('result_json'):
            try:
                result=project_result(json.loads(item['result_json']),item.get('plan_id'),item.get('practice_id'),feedback)
                item.update(result_json=json.dumps(result,ensure_ascii=False),score=result['score'],total_score=result['total_score'])
            except (ValueError,KeyError,TypeError):
                pass
        output.append(item)
    return output
