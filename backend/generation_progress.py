"""Bounded generation workers and real task completion events."""
import json
import logging
from queue import Queue, Empty
from threading import Lock, Thread, BoundedSemaphore

from fastapi import HTTPException
from fastapi.responses import StreamingResponse

STAGES = [('profile', '学习画像解析'), ('rag1', '初次知识检索'),
          ('diagnosis', '薄弱点诊断'), ('rag2', '针对性知识检索'),
          ('plan', '学习路径'), ('doc', '讲解文档'), ('mindmap', '思维导图'),
          ('quiz', '练习题'), ('code', '代码案例'), ('reading', '拓展阅读'),
          ('verify', '内容审核'), ('save', '保存完整方案')]
CAPACITY = BoundedSemaphore(2)


class Progress:
    def __init__(self, emit):
        self.emit = emit
        self.lock = Lock()
        self.states = {key: 'pending' for key, _ in STAGES}

    def __call__(self, key, status):
        with self.lock:
            self.states[key] = status
            self.emit({'type': 'progress', 'stages': [
                {'key': k, 'title': title, 'desc': '', 'status': self.states[k]}
                for k, title in STAGES],
                'percent': sum(s == 'done' for s in self.states.values()) * 100 // len(STAGES)})


def stream_generation(work):
    if not CAPACITY.acquire(blocking=False):
        raise HTTPException(429, '生成任务较多，请稍后重试。')
    queue = Queue()
    progress = Progress(queue.put)

    def worker():
        try:
            queue.put({'type': 'result', 'payload': work(progress)})
        except Exception:
            logging.exception('Learning plan generation failed')
            failed = next((title for key, title in STAGES if progress.states[key] == 'failed'), '方案生成')
            queue.put({'type': 'error', 'message': f'{failed}失败，请稍后重试。'})
        finally:
            queue.put(None)
            CAPACITY.release()

    try:
        Thread(target=worker, daemon=True).start()
    except Exception:
        CAPACITY.release()
        raise

    def events():
        # Work continues to save the plan if the browser disconnects.
        while True:
            try:
                event = queue.get(timeout=15)
            except Empty:
                event = {'type': 'heartbeat'}
            if event is None:
                break
            yield json.dumps(event, ensure_ascii=False) + '\n'

    return StreamingResponse(events(), media_type='application/x-ndjson',
                             headers={'Cache-Control': 'no-cache', 'X-Accel-Buffering': 'no'})
