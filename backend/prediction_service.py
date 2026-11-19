import json
from contextlib import closing
from fastapi import HTTPException
from .animation_trace import animation_trace
from .database import get_connection


def prediction_spec(topic):
    trace = animation_trace(topic)
    if topic == 'list-insert':
        step, question = 1, '新节点 s 已创建。为了不丢失原后继，下一步先执行哪条语句？'
        options = ['s->next = p->next', 'p->next = s', 's->next = p']
        correct, explanation = options[0], '先保存原后继，再改变前驱的 next 指针。'
    elif topic == 'list-delete':
        step, question = 1, 'q 已指向待删除节点。下一步怎样安全地删除它？'
        options = ['delete q', 'p->next = q->next', 'p = q']
        correct, explanation = options[1], '先让前驱越过 q，之后才释放 q，避免读取已释放内存。'
    elif topic.startswith('tree-'):
        visit = next(i for i,s in enumerate(trace['steps']) if s['output'])
        step, question = visit-1, '按照当前遍历规则，下一个加入输出序列的节点是哪一个？'
        options = ['A','B','C','D','E']
        correct = trace['steps'][visit]['output'][-1]
        explanation = {'tree-preorder':'前序先访问根节点 A。','tree-inorder':'中序先处理左子树，最先访问 D。',
                       'tree-postorder':'后序先处理左右子树，最先访问叶节点 D。'}[topic]
    else:
        step, question = 2, '现在比较 5 和 1。为了升序排列，下一步应当怎么做？'
        options = ['交换这两个元素', '保持不变']
        correct, explanation = options[0], '5 大于 1，因此交换相邻元素，让较大的元素向右移动。'
    return {'id':topic+'-v1-first','before_step':step,'question':question,'options':options,
            'correct_answer':correct,'explanation':explanation}


def public_checkpoint(topic):
    return {k:v for k,v in prediction_spec(topic).items() if k not in ('correct_answer','explanation')}


def prediction_history(student_id, topic):
    with closing(get_connection()) as conn:
        row=conn.execute('SELECT result_json FROM animation_predictions WHERE student_id=? AND topic=? ORDER BY id DESC LIMIT 1',
                         (student_id,topic)).fetchone()
    return json.loads(row['result_json']) if row else None


def submit_prediction(student_id, req):
    spec=prediction_spec(req.topic)
    if req.checkpoint != spec['id'] or req.answer not in spec['options']:
        raise HTTPException(422,'预测题或选项无效')
    with closing(get_connection()) as conn, conn:
        conn.execute('BEGIN IMMEDIATE')
        old=conn.execute('SELECT * FROM animation_predictions WHERE student_id=? AND submission_key=?',(student_id,str(req.submission_id))).fetchone()
        if old:
            if old['topic'] != req.topic or old['checkpoint'] != req.checkpoint or old['answer'] != req.answer:
                raise HTTPException(409,'此提交编号已用于其他答案')
            return json.loads(old['result_json'])
        result={'topic':req.topic,'checkpoint':req.checkpoint,'student_answer':req.answer,
                'is_correct':req.answer==spec['correct_answer'],'correct_answer':spec['correct_answer'],
                'explanation':spec['explanation']}
        conn.execute('''INSERT INTO animation_predictions(student_id,topic,checkpoint,answer,is_correct,submission_key,result_json)
            VALUES (?,?,?,?,?,?,?)''',(student_id,req.topic,req.checkpoint,req.answer,int(result['is_correct']),str(req.submission_id),json.dumps(result,ensure_ascii=False)))
        return result
