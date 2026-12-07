"""请求体模型。"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    employee_no: str
    password: str


class ClockAdvanceIn(BaseModel):
    minutes: Optional[int] = None
    hours: Optional[float] = None
    days: Optional[float] = None


class ClockSetIn(BaseModel):
    now_min: int = Field(ge=0, le=100_000)


class ShiftCreateIn(BaseModel):
    store_id: Optional[str] = None
    post_id: str
    assignee_id: str
    start_min: int = Field(ge=0, le=100_000)
    end_min: int = Field(ge=0, le=100_000)


class ShiftUpdateIn(BaseModel):
    post_id: Optional[str] = None
    assignee_id: Optional[str] = None
    start_min: Optional[int] = Field(default=None, ge=0, le=100_000)
    end_min: Optional[int] = Field(default=None, ge=0, le=100_000)


class PublishIn(BaseModel):
    shift_ids: list[str] = Field(default_factory=list)
    week_index: Optional[int] = None


class ConfirmIn(BaseModel):
    note: str = ""


class SkillIn(BaseModel):
    employee_id: str
    post_id: str
    valid_from_min: int = Field(ge=0, le=100_000)
    valid_to_min: Optional[int] = Field(default=None, ge=0, le=100_000)
    note: str = ""


class SkillUpdateIn(BaseModel):
    valid_from_min: Optional[int] = Field(default=None, ge=0, le=100_000)
    valid_to_min: Optional[int] = Field(default=None, ge=0, le=100_000)
    note: Optional[str] = None


class SwapCreateIn(BaseModel):
    kind: Literal["delegate", "swap"]
    orig_shift_id: str
    replacement_employee_id: str
    reverse_shift_id: Optional[str] = None
    requester_id: Optional[str] = None


class ConsentIn(BaseModel):
    decision: Literal["consent", "withdraw"]
    note: str = ""


class ReasonIn(BaseModel):
    reason: str = ""
    note: str = ""


class CheckinIn(BaseModel):
    shift_id: str


class DayQuery(BaseModel):
    day: Optional[int] = None


# ---------------------------------------------------------------- 岗位带教与资格

class EnrollmentIn(BaseModel):
    employee_id: str
    post_id: str
    note: str = ""


class LearningIn(BaseModel):
    enrollment_id: Optional[str] = None
    employee_id: Optional[str] = None
    post_id: Optional[str] = None
    module_key: str
    kind: Literal["initial", "remedial"] = "initial"
    mentor_id: str
    duration_minutes: Optional[int] = Field(default=None, ge=1, le=600)
    completed_clock_min: Optional[int] = Field(default=None, ge=0, le=100_000)
    note: str = ""


class MentorConfirmIn(BaseModel):
    note: str = ""


class ExaminerQualIn(BaseModel):
    employee_id: str
    post_id: str
    standard_id: Optional[str] = None
    valid_from_min: int = Field(ge=0, le=100_000)
    valid_to_min: Optional[int] = Field(default=None, ge=0, le=100_000)
    note: str = ""


class ExamScheduleIn(BaseModel):
    enrollment_id: Optional[str] = None
    employee_id: Optional[str] = None
    post_id: Optional[str] = None
    module_key: str
    examiner_id: str
    scheduled_start_min: int = Field(ge=0, le=100_000)
    exam_duration_min: Optional[int] = Field(default=None, ge=1, le=240)
    prep_minutes: Optional[int] = Field(default=None, ge=0, le=240)


class ObservationIn(BaseModel):
    step_id: str
    result: Literal["ok", "issue"]
    note: str = ""


class ExamResultIn(BaseModel):
    verdict: Literal["pass", "return"]
    observations: list[ObservationIn] = Field(default_factory=list)
    return_reason: str = ""


class CoverageItemIn(BaseModel):
    module_key: str
    covered: bool
    source_standard_id: Optional[str] = None
    source_module_key: Optional[str] = None
    rationale: str = ""


class CoverageIn(BaseModel):
    items: list[CoverageItemIn]


class StandardPublishIn(BaseModel):
    post_id: str
    id: Optional[str] = None
    version: Optional[int] = Field(default=None, ge=1)
    code: Optional[str] = None
    title: str
    change_note: str = ""
    modules: list[dict] = Field(default_factory=list)


class ExaminerInvalidationIn(BaseModel):
    examiner_id: str
    day_index: int = Field(ge=0, le=60)
    post_id: str = "post-kitchen"
    reason: str = ""


class ReviewResolveIn(BaseModel):
    decision: Literal["uphold", "overturn"]
    resolution: str = ""
