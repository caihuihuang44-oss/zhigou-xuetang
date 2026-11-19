"""Authenticated saved-code judging in bounded WebAssembly workers, never native C."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
from contextlib import closing, contextmanager
from threading import BoundedSemaphore, Lock

from fastapi import HTTPException
from .database import get_connection
from .programming_service import _attempt, _question
from .programming_testcases import test_suite

ROOT = Path(__file__).resolve().parent/'wasm_toolchain'
_capacity = BoundedSemaphore(1)
_guard = Lock()
_active = set()


def runner_status():
    manifest_path=ROOT/'manifest.json'
    available=bool(shutil.which('node') and manifest_path.is_file())
    if available:
        try:
            manifest=json.loads(manifest_path.read_text(encoding='utf-8'))
            available=all((ROOT/value['path']).is_file() and (ROOT/value['path']).stat().st_size==value['bytes']
                          for value in manifest['files'].values())
        except (OSError,ValueError,KeyError):
            available=False
    return {'available':available,'runtime':'WebAssembly / C11',
            'message':'隔离编译环境已就绪' if available else '隔离编译环境尚未就绪，请先在后端完成工具链安装。',
            'limits':{'compile_seconds':30,'case_seconds':2,'program_memory_mb':64,'output_characters':16384}}


def execute_suite(code, suite):
    node=shutil.which('node')
    if not node or not runner_status()['available']:
        raise HTTPException(503,'隔离编译环境尚未就绪，代码已保存，可稍后运行。')
    payload={'code':code,'harness':suite['harness'],'cases':suite['cases'],'link_flags':suite.get('link_flags',[])}
    # The child never receives model keys, app tokens, or inherited Node options.
    env={name:os.environ[name] for name in ('SYSTEMROOT','WINDIR','TEMP','TMP','PATH') if name in os.environ}
    try:
        result=subprocess.run([node,'--max-old-space-size=192','--wasm-max-mem-pages=8192',
            '--wasm-max-table-size=100000',str(ROOT/'runner.cjs')],input=json.dumps(payload),
            encoding='utf-8',errors='replace',capture_output=True,timeout=60,env=env,
            cwd=ROOT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        data=json.loads(result.stdout)
    except subprocess.TimeoutExpired:
        raise HTTPException(503,'运行服务超时，代码已保存，可稍后重试。') from None
    except (OSError,ValueError):
        raise HTTPException(503,'隔离运行服务暂时不可用，代码已保存。') from None
    if data.get('status')=='unavailable' or result.returncode:
        raise HTTPException(503,'隔离编译环境未通过检查，代码已保存，可修复环境后重试。')
    if data.get('status') not in ('tested','compile_error','compile_timeout','output_limit','runtime_error'):
        raise HTTPException(503,'运行结果不完整，请稍后重试。')
    if data['status']=='tested' and len(data.get('cases',[]))!=len(suite['cases']):
        raise HTTPException(503,'测试结果未完整返回，请稍后重试。')
    cases=[]
    for number,(case,actual) in enumerate(zip(suite['cases'],data.get('cases',[])),1):
        cases.append({'number':number,'title':case['title'],'input':case.get('description',case['title']),'expected':case['expected'].strip(),
                      'actual':str(actual.get('output',''))[:16384], 'stderr':str(actual.get('stderr',''))[:16384], 'status':actual.get('status','runtime_error'),
                      'passed':actual.get('status')=='finished' and actual.get('output')==case['expected'].strip(),
                      'message':str(actual.get('message',''))[:500]})
    return {'status':data['status'],'compiler_output':str(data.get('compiler_output',data.get('output','')))[:16384],
            'message':str(data.get('message',''))[:500], 'passed':sum(case['passed'] for case in cases),
            'total':len(suite['cases']),'cases':cases,'runtime':'WebAssembly / C11',
            'scope':'仅代表这组功能与边界用例的运行结果，不证明所有情况、复杂度或完全掌握。'}


@contextmanager
def _run_slot(student_id,attempt_id):
    key=(str(student_id),attempt_id)
    with _guard:
        if key in _active:raise HTTPException(409,'这份代码正在运行，请稍后刷新结果。')
        if not _capacity.acquire(blocking=False):raise HTTPException(429,'运行环境正在处理其他代码，请稍后重试。')
        _active.add(key)
    try:
        yield
    finally:
        with _guard:_active.discard(key)
        _capacity.release()


def _saved(conn,student_id,attempt_id,version):
    row=conn.execute('SELECT * FROM programming_runs WHERE student_id=? AND attempt_id=? AND suite_version=?',
                     (student_id,attempt_id,version)).fetchone()
    if not row:return None
    return {**json.loads(row['result_json']),'id':row['id'],'attempt_id':row['attempt_id'],
            'suite_version':row['suite_version'],'created_at':row['created_at']}


def saved_run(student_id,attempt_id):
    with closing(get_connection()) as conn:
        row=_attempt(conn,student_id,attempt_id)
        suite=test_suite(row['question_id'])
        return {'supported':bool(suite),'result':_saved(conn,student_id,attempt_id,suite['version']) if suite else None}


def judge_programming(student_id,attempt_id):
    with closing(get_connection()) as conn:
        row=_attempt(conn,student_id,attempt_id)
        suite=test_suite(row['question_id'])
        if suite is None:raise HTTPException(422,'这道方案题尚无经过校验的运行用例，可保存代码并使用 AI 静态评阅。')
        cached=_saved(conn,student_id,attempt_id,suite['version'])
        if cached:return cached
        _question(conn,student_id,row['question_id'])
        code=row['code']
    with _run_slot(student_id,attempt_id):
        result=execute_suite(code,suite)
        result['code_sha256']=hashlib.sha256(code.encode('utf-8')).hexdigest()
        with closing(get_connection()) as conn,conn:
            conn.execute('BEGIN IMMEDIATE')
            _attempt(conn,student_id,attempt_id)
            _question(conn,student_id,row['question_id'])
            conn.execute('INSERT OR IGNORE INTO programming_runs(student_id,attempt_id,suite_version,result_json) VALUES (?,?,?,?)',
                         (student_id,attempt_id,suite['version'],json.dumps(result,ensure_ascii=False)))
            return _saved(conn,student_id,attempt_id,suite['version'])
