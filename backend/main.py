import traceback
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, Query
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from .request_models import (FullGenerateRequest, LoginRequest, RegisterRequest, TutorChatRequest,
    RagQueryRequest, QuizRequest, TutorConversationRequest, TutorMessageRequest, ProgressRequest,
    LearningReflectionRequest, ArtifactRequest, PracticeStartRequest, PredictionRequest, QuestionFeedbackRequest, ReviewStartRequest, PracticeHintRequest)

from .generation_progress import stream_generation
from .agent import run_full_agent, run_tutor_agent
from .knowledge import retrieve_knowledge
from .knowledge_core.store import knowledge_store


from .database import (
    init_database,

    get_tasks,

    get_wrong_answers,
    get_quiz_history,

    get_progress,
    save_progress,

    create_conversation,
    get_conversation,
    get_conversations,
    save_message,
    get_messages
    ,save_generated_resource
    ,get_generated_resource
    ,get_generated_resources
)

from .profile_evolution import build_profile_evolution
from .profile_service import load_profile, merge_profiles
from .plan_service import save_learning_plan, list_learning_plans, get_learning_plan
from .history_scope import (BUILTIN_COURSE_ID, course_filters, course_meta, course_portrait,
                            filter_plans, plan_course_map, record_in_scope, scoped_records)
from .question_feedback import list_feedback, save_feedback, project_result, project_history
from .quiz_service import submit_quiz_atomic
from .tutor_service import tutor_chat_atomic, public_tutor_message
from .prediction_service import public_checkpoint, prediction_history, submit_prediction
from .daily_learning import daily_learning, mark_explanation, today_key
from .practice_service import learning_hub, start_practice, defer_practice, start_review, record_practice_hint, current_course_profile
from .request_models import ProgrammingSubmitRequest
from .programming_service import (programming_questions, programming_attempts, programming_history,
                                  programming_attempt, submit_programming, review_programming)
from .programming_judge import runner_status, saved_run, judge_programming

from .auth_service import (
    create_session,
    create_user,
    get_user_by_session,
    login_user, enforce_login_limit, clear_login_failures, revoke_session
)
from .animation_trace import animation_trace, recommended_topic
from .resource_generator import generate_animation, generate_ppt
from .course_pack.router import router as course_router
from .course_pack.storage import attach_plan_course, fail_stale_builds, get_course

# -------------------------------
# 初始化数据库（程序启动时自动创建）
# -------------------------------
init_database()

# 后台建包线程与 API 同进程：重启后遗留的 processing 任务已无线程接手，直接标记失败。
try:
    fail_stale_builds()
except Exception:
    traceback.print_exc()

knowledge_store.initialize()

app = FastAPI(
    title="EduAgent Backend",
    description="基于多智能体与RAG的《数据结构》个性化学习资源生成系统",
    version="1.0.0"
)


@app.get('/api/health')
def health():
    # Connection health, without calling the model or consuming model quota.
    return {'status': 'ok', 'day': today_key()}


# 允许前端跨域访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("EDUAGENT_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 多课程扩展（纯增量路由）：不传 course_id 时所有旧接口行为保持不变
app.include_router(course_router)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Never echo submitted passwords, tokens or other request values in errors.
    return JSONResponse(status_code=422, content={"detail": [
        {"loc": list(error["loc"]), "msg": error["msg"], "type": error["type"]}
        for error in exc.errors()
    ]})


def get_current_user(
    authorization: Optional[str] = Header(default=None),
    access_token: Optional[str] = None,
):
    token = access_token
    if authorization:
        scheme, _, credentials = authorization.partition(" ")
        if scheme.lower() == "bearer" and credentials:
            token = credentials

    user = get_user_by_session(token or "")
    if user is None:
        raise HTTPException(status_code=401, detail="登录已失效，请重新登录")
    return user


def require_same_student(current_user: dict, requested_student_id: str):
    if str(current_user["id"]) != str(requested_student_id):
        raise HTTPException(status_code=403, detail="无权访问其他账号的记录")
    return str(current_user["id"])


def require_plan(student_id: str, plan_id: int):
    plan = get_learning_plan(student_id, plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail="学习方案不存在")
    return plan


@app.get("/")
def root():
    return {
        "message": "EduAgent 后端服务运行中",
        "docs": "/docs"
    }


@app.post("/api/register")
def register(req:RegisterRequest):
    try:
        user_id = create_user(req.username, req.password, req.nickname or req.username)
    except sqlite3.IntegrityError:
        raise HTTPException(status_code=409, detail="用户名已存在")


    return {
        "code":200,
        "message":"注册成功",
        "student_id":user_id
    }

@app.post("/api/login")
def login(req: LoginRequest, request: Request):
    enforce_login_limit(req.username, request.client.host if request.client else "unknown")

    user = login_user(
        req.username,
        req.password
    )


    if user is None:
        raise HTTPException(
            status_code=401,
            detail="用户名或密码错误"
        )


    clear_login_failures(req.username)
    return {
        "code":200,
        "message":"登录成功",
        "student_id":user["id"],
        "access_token": create_session(user["id"]),
        "token_type": "bearer"
    }


@app.post("/api/logout")
def logout_session(authorization: Optional[str] = Header(default=None)):
    if authorization:
        scheme, _, token = authorization.partition(' ')
        if scheme.lower() == 'bearer' and token:
            revoke_session(token)
    return {"code": 200}


@app.post("/api/rag/query")
def rag_query(req: RagQueryRequest):
    result = retrieve_knowledge(req.query, top_k=req.top_k, max_context_chars=req.max_context_chars, preview_chars=req.preview_chars)

    return {
        "code": 200,
        "message": "知识库检索成功",
        "data": result
    }



@app.post("/api/quiz/submit")
def submit_quiz(req: QuizRequest, current_user: dict = Depends(get_current_user)):
    student_id=str(current_user['id'])
    result=submit_quiz_atomic(student_id, req.plan_id, str(req.submission_id), req.answers, req.practice_id)
    return project_result(result,req.plan_id,req.practice_id,list_feedback(student_id))


@app.get('/api/programming/questions')
def coding_questions(plan_id: Optional[int] = None, current_user: dict = Depends(get_current_user)):
    return {'questions':programming_questions(str(current_user['id']),plan_id)}


@app.get('/api/programming/attempts')
def coding_history(question_id: Optional[str] = Query(None,min_length=1,max_length=100),
                   before_id: Optional[int] = Query(None,ge=1,le=9223372036854775807),
                   page_size: int = Query(10,ge=1,le=50), current_user: dict = Depends(get_current_user)):
    if question_id is not None:
        return programming_history(str(current_user['id']),question_id,before_id,page_size)
    return {'attempts':programming_attempts(str(current_user['id']))}


@app.get('/api/programming/attempts/{attempt_id}')
def coding_attempt(attempt_id: int, current_user: dict = Depends(get_current_user)):
    return programming_attempt(str(current_user['id']),attempt_id)


@app.post('/api/programming/submit')
def coding_submit(req: ProgrammingSubmitRequest, current_user: dict = Depends(get_current_user)):
    return submit_programming(str(current_user['id']),req.question_id,req.code,str(req.submission_id))


@app.post('/api/programming/attempts/{attempt_id}/review')
def coding_review(attempt_id: int, current_user: dict = Depends(get_current_user)):
    return review_programming(str(current_user['id']),attempt_id)


@app.get('/api/programming/runner-status')
def coding_runner_status(current_user: dict = Depends(get_current_user)):
    return runner_status()


@app.get('/api/programming/attempts/{attempt_id}/run')
def coding_saved_run(attempt_id: int, current_user: dict = Depends(get_current_user)):
    return saved_run(str(current_user['id']),attempt_id)


@app.post('/api/programming/attempts/{attempt_id}/run')
def coding_run(attempt_id: int, current_user: dict = Depends(get_current_user)):
    return judge_programming(str(current_user['id']),attempt_id)


@app.post("/api/questions/feedback")
def report_question(req: QuestionFeedbackRequest, current_user: dict = Depends(get_current_user)):
    return save_feedback(str(current_user['id']),req)


@app.get("/api/learning/hub")
def read_learning_hub(current_user: dict = Depends(get_current_user)):
    return learning_hub(str(current_user['id']))


@app.post("/api/learning/today/rebuild")
def rebuild_today(current_user: dict = Depends(get_current_user)):
    student_id = str(current_user['id'])
    return daily_learning(student_id, learning_hub(student_id), rebuild=True,
                          course=current_course_profile(student_id))


@app.post("/api/learning/today/explanation")
def finish_explanation(current_user: dict = Depends(get_current_user)):
    return mark_explanation(str(current_user['id']))


@app.post("/api/practice/start")
def begin_practice(req: PracticeStartRequest, current_user: dict = Depends(get_current_user)):
    return start_practice(str(current_user['id']), req.attempt_id, req.question_index, req.reason)


@app.post('/api/practice/{practice_id}/hint')
def practice_hint(practice_id: int, req: PracticeHintRequest, current_user: dict = Depends(get_current_user)):
    return record_practice_hint(str(current_user['id']),practice_id,req.level)


@app.post('/api/reviews/start')
def begin_review(req: ReviewStartRequest, current_user: dict = Depends(get_current_user)):
    return start_review(str(current_user['id']),req.plan_id,req.question_index)


@app.post("/api/practice/{practice_id}/defer")
def postpone_practice(practice_id: int, current_user: dict = Depends(get_current_user)):
    return defer_practice(str(current_user['id']), practice_id)


@app.post("/api/quiz/answer")
def save_answer(current_user: dict = Depends(get_current_user)):
    raise HTTPException(410, "请使用完整练习提交接口，一次性保存全部作答")


@app.get("/api/quiz/history/{student_id}")
def quiz_history(student_id: str, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, student_id)

    history = project_history(get_quiz_history(student_id), list_feedback(student_id))

    return {
        "code":200,
        "message":"查询测试历史成功",
        "data":[
            dict(item)
            for item in history
        ]
    }

@app.get("/api/quiz/wrong/{student_id}")
def wrong_answers(student_id: str, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, student_id)

    wrongs = get_wrong_answers(
        student_id
    )

    return {
        "code":200,
        "message":"查询错题成功",
        "data":[
            dict(item)
            for item in wrongs
        ]
    }

@app.get("/api/progress/{student_id}")
def progress(student_id: str, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, student_id)

    result = get_progress(
        student_id
    )

    return {
        "code":200,
        "message":"查询学习进度成功",
        "data":[
            dict(item)
            for item in result
        ]
    }


@app.post("/api/progress")
def save_resource_progress(req: ProgressRequest, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, req.student_id)
    if req.plan_id is not None:
        require_plan(student_id, req.plan_id)
    progress_id = save_progress(
        student_id,
        req.resource_name,
        max(0, min(100, req.progress)),
        1 if req.completed else 0,
        **({"plan_id": req.plan_id} if req.plan_id is not None else {}),
    )
    return {"code": 200, "progress_id": progress_id, "message": "学习进度保存成功"}


@app.post("/api/learning/reflect")
def reflect_on_learning(req: LearningReflectionRequest, current_user: dict = Depends(get_current_user)):
    raise HTTPException(410, "学习反馈已由后端在提交练习时自动保存")

@app.post("/api/tutor/create")
def create_tutor(req:TutorConversationRequest, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, req.student_id)

    conversation_id = create_conversation(
        student_id,
        req.title
    )

    return {
        "code":200,
        "conversation_id":conversation_id,
        "message":"创建聊天成功"
    }

@app.post("/api/tutor/message")
def tutor_message(req:TutorMessageRequest, current_user: dict = Depends(get_current_user)):
    conversation = get_conversation(req.conversation_id)
    if conversation is None or str(conversation["student_id"]) != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="无权修改其他账号的聊天记录")

    save_message(
        req.conversation_id,
        req.sender,
        req.message
    )

    return {
        "code":200,
        "message":"消息保存成功"
    }


@app.get("/api/tutor/history/{conversation_id}")
def tutor_history(conversation_id:int, current_user: dict = Depends(get_current_user)):
    conversation = get_conversation(conversation_id)
    if conversation is None or str(conversation["student_id"]) != str(current_user["id"]):
        raise HTTPException(status_code=403, detail="无权查看其他账号的聊天记录")

    messages = get_messages(
        conversation_id
    )

    return {
        "code":200,
        "data":[
            public_tutor_message(item)
            for item in messages
        ]
    }


@app.post("/api/agent/tutor-chat")
def tutor_chat(req: TutorChatRequest, current_user: dict = Depends(get_current_user)):
    """
    智能辅导问答接口。

    前端可在未生成完整方案时直接提问；
    如果已经生成学习方案，可以把 profile、diagnosis、quiz_summary、chat_history 一并传入，
    后端会结合 RAG 知识库生成更个性化的辅导回答。
    """
    student_id = str(current_user["id"])
    if req.student_id is not None:
        require_same_student(current_user, req.student_id)
    if req.course_id is not None and get_course(student_id, req.course_id) is None:
        raise HTTPException(status_code=404, detail="课程不存在")

    try:
        return tutor_chat_atomic(student_id, req, run_tutor_agent)

    except HTTPException:
        raise
    except Exception as exc:
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Service temporarily unavailable; please retry"
        )



@app.post("/api/agent/full-generate")
def full_generate(req: FullGenerateRequest, request: Request, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, req.student_id)
    def work(progress=None):
        # course_id 为空时完全沿用原来的调用方式，保证旧行为与旧测试不受影响。
        if req.course_id:
            result = (run_full_agent(req.message, on_progress=progress, course_id=req.course_id)
                      if progress else run_full_agent(req.message, course_id=req.course_id))
        else:
            result = run_full_agent(req.message, on_progress=progress) if progress else run_full_agent(req.message)
        if progress:
            progress('save', 'running')
        try:
            previous_profile = load_profile(student_id, req.course_id)
            result["profile"] = merge_profiles(previous_profile, result["profile"])
            plan_id = save_learning_plan(student_id, req.message, result, course_id=req.course_id)
            if req.course_id:
                attach_plan_course(plan_id, req.course_id)
        except Exception:
            if progress:
                progress('save', 'failed')
            raise
        if progress:
            progress('save', 'done')
        return {"code": 200, "message": "完整学习方案已生成并保存",
                "student_id": student_id, "plan_id": plan_id, "data": result}

    if 'application/x-ndjson' in request.headers.get('accept', ''):
        return stream_generation(work)
    try:
        return work()

    except Exception as exc:
        traceback.print_exc()

        raise HTTPException(
            status_code=500,
            detail="Service temporarily unavailable; please retry"
        )
    

@app.get("/api/plans/{plan_id}")
def read_learning_plan(plan_id: int, current_user: dict = Depends(get_current_user)):
    student_id = str(current_user["id"])
    return {"code": 200, "plan": require_plan(student_id, plan_id)}


@app.get("/api/student/{student_id}")
def get_student_info(student_id: str,
                     course_id: Optional[int] = Query(default=None, ge=0),
                     current_user: dict = Depends(get_current_user)):
    """Read the student's saved learning history.

    ``course_id`` is optional: omit it for every course (legacy behaviour),
    pass ``0`` for the built-in data-structures course, or pass the id of one of
    the caller's uploaded courses. The response always describes the current
    course and returns its portrait in ``course_profile``.
    """
    student_id = require_same_student(current_user, student_id)

    all_plans = list_learning_plans(student_id)
    if course_id:
        # 已删除的课程仍可能留有历史方案；只允许筛选本人课程或本人方案所属课程。
        owns_course = get_course(student_id, course_id) is not None or any(
            (plan.get("course_id") or 0) == course_id for plan in all_plans)
        if not owns_course:
            raise HTTPException(status_code=404, detail="课程不存在")

    plan_courses = plan_course_map(all_plans)
    plans = filter_plans(all_plans, course_id)
    current_course_id = course_id
    if current_course_id is None:
        current_course_id = plans[0].get("course_id") if plans else None

    # 学习画像按课程隔离；未传筛选条件时使用最近方案所属课程。
    profile = load_profile(student_id, current_course_id)
    tasks = get_tasks(student_id) if course_id in (None, BUILTIN_COURSE_ID) else []
    feedback = scoped_records(list_feedback(student_id), plan_courses, course_id)
    quiz_history = scoped_records(
        project_history(get_quiz_history(student_id), feedback), plan_courses, course_id)
    wrong_answers = scoped_records(get_wrong_answers(student_id), plan_courses, course_id)
    progress_rows = scoped_records(get_progress(student_id), plan_courses, course_id)
    conversations = get_conversations(student_id)
    generated_resources = scoped_records(get_generated_resources(student_id), plan_courses, course_id)
    hub = learning_hub(student_id)
    review_queue = [item for item in hub['review_queue']
                    if record_in_scope(item, plan_courses, course_id)]

    return {
        "code": 200,
        "student_id": student_id,
        "profile": profile,
        "course_id": current_course_id,
        "course": course_meta(student_id, current_course_id),
        "course_profile": course_portrait(current_course_id),
        "history_courses": course_filters(student_id, all_plans),
        "filtered_course_id": course_id,
        "plans": plans,
        "latest_plan": get_learning_plan(student_id, plans[0]["id"]) if plans else None,
        "tasks": [
            dict(task)
            for task in tasks
        ],
        "question_feedback": feedback,
        "today": hub['today'],
        "review_queue": review_queue,
        "quiz_history": [dict(item) for item in quiz_history],
        "profile_evolution": build_profile_evolution(quiz_history),
        "wrong_answers": [dict(item) for item in wrong_answers],
        "progress": [dict(item) for item in progress_rows],
        "conversations": [
            {
                **dict(conversation),
                "messages": [public_tutor_message(message) for message in get_messages(conversation["id"])],
            }
            for conversation in conversations
        ],
        "generated_resources": [
            {
                "id": item["id"],
                "plan_id": item["plan_id"],
                "course_id": item["course_id"],
                "resource_type": item["resource_type"],
                "title": item["title"],
                "status": item["status"],
                "create_time": item["create_time"],
                "download_url": f"/api/resources/download/{item['id']}",
            }
            for item in generated_resources
        ],
    }


@app.post("/api/resources/ppt")
def create_ppt_resource(req: ArtifactRequest, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, req.student_id)
    if req.plan_id is not None:
        require_plan(student_id, req.plan_id)
    if not req.plan.strip():
        raise HTTPException(status_code=400, detail="请先生成学习方案")
    try:
        path = generate_ppt(student_id, req.profile, req.plan)
        resource_id = save_generated_resource(student_id, "ppt", "个性化学习课件", str(path), plan_id=req.plan_id)
        return {
            "code": 200,
            "resource_id": resource_id,
            "plan_id": req.plan_id,
            "title": "个性化学习课件",
            "download_url": f"/api/resources/download/{resource_id}",
        }
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"PPT 生成失败: {exc}")


@app.post("/api/resources/animation/trace")
def read_animation_trace(req: ArtifactRequest, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, req.student_id)
    if req.plan_id is not None:
        require_plan(student_id, req.plan_id)
    topic = req.topic or recommended_topic(req.profile, req.diagnosis)
    trace = animation_trace(topic)
    trace['checkpoints'] = [public_checkpoint(topic)]
    trace['previous_prediction'] = prediction_history(student_id,topic)
    return trace


@app.post("/api/animation/predict")
def answer_animation_prediction(req: PredictionRequest, current_user: dict = Depends(get_current_user)):
    return submit_prediction(str(current_user['id']), req)


@app.post("/api/resources/animation")
def create_animation_resource(req: ArtifactRequest, current_user: dict = Depends(get_current_user)):
    student_id = require_same_student(current_user, req.student_id)
    if req.plan_id is not None:
        require_plan(student_id, req.plan_id)
    try:
        topic = req.topic or recommended_topic(req.profile, req.diagnosis)
        title = animation_trace(topic)["title"]
        path = generate_animation(student_id, req.profile, req.diagnosis, topic=topic)
        resource_id = save_generated_resource(student_id, "animation", title, str(path), plan_id=req.plan_id)
        return {
            "code": 200,
            "resource_id": resource_id,
            "plan_id": req.plan_id,
            "title": title,
            "download_url": f"/api/resources/download/{resource_id}",
        }
    except Exception as exc:
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"动画生成失败: {exc}")


@app.get("/api/resources/download/{resource_id}")
def download_generated_resource(resource_id: int, current_user: dict = Depends(get_current_user)):
    item = get_generated_resource(resource_id)
    if item is None or str(item["student_id"]) != str(current_user["id"]):
        raise HTTPException(status_code=404, detail="资源不存在")
    path = Path(item["file_path"]).resolve()
    generated_root = (Path(__file__).resolve().parent / "generated").resolve()
    if generated_root not in path.parents or not path.is_file():
        raise HTTPException(status_code=404, detail="资源文件不存在")
    media_type = "application/vnd.openxmlformats-officedocument.presentationml.presentation" if item["resource_type"] == "ppt" else "image/gif"
    return FileResponse(path, media_type=media_type, filename=path.name)

