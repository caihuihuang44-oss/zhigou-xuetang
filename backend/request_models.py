import json
from typing import Annotated, Any, Dict, List, Literal, Optional
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

StudentId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=32, pattern=r'^\d+$')]
NonemptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class RequestModel(BaseModel):
    model_config = ConfigDict(extra='forbid')

    @model_validator(mode='after')
    def bounded_payload(self):
        if len(json.dumps(self.model_dump(mode='json'), ensure_ascii=False)) > 128_000:
            raise ValueError('请求内容过长，请缩短输入')
        return self


class FullGenerateRequest(RequestModel):
    message: NonemptyText = Field(max_length=12000)
    student_id: StudentId
    # 可选：使用已上传教材生成的课程包；为空时使用内置《数据结构》课程。
    course_id: Optional[int] = Field(default=None, gt=0, strict=True)


class LoginRequest(RequestModel):
    username: NonemptyText = Field(max_length=128)
    password: str = Field(min_length=1, max_length=128)


class RegisterRequest(RequestModel):
    username: NonemptyText = Field(min_length=3, max_length=32)
    password: str = Field(min_length=8, max_length=128)
    nickname: Annotated[str, StringConstraints(strip_whitespace=True)] = Field(default='', max_length=40)

    @field_validator('username')
    @classmethod
    def username_characters(cls, value):
        if not all(c.isalnum() or c in '_.-' for c in value):
            raise ValueError('账号仅支持文字、数字、下划线、点和短横线')
        return value

    @field_validator('password')
    @classmethod
    def nonblank_password(cls, value):
        if not value.strip():
            raise ValueError('密码不能全部为空白字符')
        return value


class TutorChatRequest(RequestModel):
    request_id: Optional[UUID] = None
    question: NonemptyText = Field(max_length=4000)
    student_id: Optional[StudentId] = None
    profile: Optional[Dict[str, Any]] = None
    diagnosis: Optional[Any] = None
    quiz_summary: Optional[Dict[str, Any]] = None
    chat_history: Optional[List[Dict[str, str]]] = Field(default=None, max_length=20)
    knowledge_sources: Optional[List[Dict[str, Any]]] = Field(default=None, max_length=20)
    conversation_id: Optional[int] = Field(default=None, gt=0, strict=True)
    # 可选：使用上传教材生成的课程包回答；为空时使用内置《数据结构》知识库。
    course_id: Optional[int] = Field(default=None, gt=0, strict=True)


class RagQueryRequest(RequestModel):
    query: NonemptyText = Field(max_length=4000)
    top_k: Optional[int] = Field(default=None, ge=1, le=8, strict=True)
    max_context_chars: Optional[int] = Field(default=None, ge=800, le=12000, strict=True)
    preview_chars: Optional[int] = Field(default=None, ge=60, le=400, strict=True)


class SubmittedAnswer(RequestModel):
    question_index: int = Field(ge=0, le=199, strict=True)
    answer: str = Field(max_length=10000)


class QuizRequest(RequestModel):
    practice_id: Optional[int] = Field(default=None, gt=0, strict=True)
    plan_id: int = Field(gt=0, strict=True)
    submission_id: UUID
    answers: List[SubmittedAnswer] = Field(max_length=200)


class TutorConversationRequest(RequestModel):
    student_id: StudentId
    title: NonemptyText = Field(default='AI学习助手', max_length=120)


class TutorMessageRequest(RequestModel):
    conversation_id: int = Field(gt=0, strict=True)
    sender: Literal['user', 'ai']
    message: NonemptyText = Field(max_length=20000)


class ProgressRequest(RequestModel):
    student_id: StudentId
    plan_id: Optional[int] = Field(default=None, gt=0, strict=True)
    resource_name: NonemptyText = Field(max_length=100)
    progress: int = Field(default=0, ge=0, le=100, strict=True)
    completed: Literal[0, 1] = 0


class LearningReflectionRequest(RequestModel):
    student_id: StudentId
    score_percent: int = Field(ge=0, le=100, strict=True)
    wrong_points: List[str] = Field(default_factory=list, max_length=100)


class ArtifactRequest(RequestModel):
    student_id: StudentId
    plan_id: Optional[int] = Field(default=None, gt=0, strict=True)
    profile: Dict[str, Any] = Field(default_factory=dict)
    diagnosis: Optional[Any] = None
    plan: str = Field(default='', max_length=60000)

    topic: Optional[Literal['list-insert', 'list-delete', 'tree-preorder', 'tree-inorder', 'tree-postorder', 'bubble-sort']] = None


class PracticeStartRequest(RequestModel):
    attempt_id: int = Field(gt=0, strict=True)
    question_index: int = Field(ge=0, le=199, strict=True)
    reason: Literal['概念不清', '代码看不懂', '粗心', '不确定']


class ReviewStartRequest(RequestModel):
    plan_id: int = Field(gt=0, strict=True)
    question_index: int = Field(ge=0, le=199, strict=True)


class PracticeHintRequest(RequestModel):
    level: int = Field(ge=1, le=2, strict=True)


class ProgrammingSubmitRequest(RequestModel):
    question_id: NonemptyText = Field(max_length=100)
    code: str = Field(min_length=1,max_length=10000)
    submission_id: UUID

    @field_validator('code')
    @classmethod
    def nonblank_code(cls, value):
        if not value.strip():
            raise ValueError('请先写下你的代码')
        return value


class PredictionRequest(RequestModel):
    topic: Literal['list-insert', 'list-delete', 'tree-preorder', 'tree-inorder', 'tree-postorder', 'bubble-sort']
    checkpoint: NonemptyText = Field(max_length=80)
    answer: NonemptyText = Field(max_length=200)
    submission_id: UUID


class QuestionFeedbackRequest(RequestModel):
    plan_id: int = Field(gt=0, strict=True)
    practice_id: Optional[int] = Field(default=None, gt=0, strict=True)
    question_index: int = Field(ge=0, le=199, strict=True)
    category: Literal['答案有疑问', '题干不清楚', '选项或解析有问题']
    note: str = Field(default='', max_length=1000)
    status: Literal['pending', 'withdrawn'] = 'pending'
