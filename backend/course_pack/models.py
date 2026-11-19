"""Request models for the course pack endpoints.

Kept local (instead of reusing ``backend.request_models``) so that this package
has no dependency on the core API module and cannot create an import cycle.
"""
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator


MAX_TEXT_CHARS = 2_000_000
MAX_BASE64_CHARS = 21_000_000


class CourseBase(BaseModel):
    model_config = ConfigDict(extra='forbid')


class CourseCreateRequest(CourseBase):
    """Upload a textbook.

    Text formats send ``content``; PDF/DOCX send base64 in ``content_base64``.
    Exactly one of the two must be present (checked below).
    """

    name: Optional[str] = Field(default=None, max_length=80)
    filename: str = Field(default='textbook.md', max_length=255)
    content: Optional[str] = Field(default=None, max_length=MAX_TEXT_CHARS)
    content_base64: Optional[str] = Field(default=None, max_length=MAX_BASE64_CHARS)
    build_profile: bool = True
    # True：立即返回 202，后台解析并轮询进度；False：保持原来的同步行为。
    async_build: bool = False

    @model_validator(mode='after')
    def exactly_one_payload(self):
        if bool(self.content) == bool(self.content_base64):
            raise ValueError('请提供 content（文本教材）或 content_base64（PDF/DOCX）其中之一')
        return self


class CourseQueryRequest(CourseBase):
    query: str = Field(min_length=1, max_length=4000)
    top_k: Optional[int] = Field(default=None, ge=1, le=8, strict=True)
    max_context_chars: Optional[int] = Field(default=None, ge=800, le=12000, strict=True)


class CourseProfileRequest(CourseBase):
    """Rebuild a course profile, optionally with a different model sample size."""

    sample_chars: Optional[int] = Field(default=None, ge=1000, le=20000, strict=True)
