"""岗位带教与资格取得路由：培训计划、报名学习、导师确认、约考、考官判定、
标准升级覆盖、考官资格回溯复核、资格详情、受影响未来班与工时统计。"""
from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends

from .. import training_service as ts
from ..db import connect
from ..deps import current_employee, get_conn, require_roles
from ..schemas import (
    CoverageIn, EnrollmentIn, ExamResultIn, ExamScheduleIn, ExaminerInvalidationIn,
    ExaminerQualIn, LearningIn, MentorConfirmIn, ReviewResolveIn, StandardPublishIn,
)
from ..serializers import employee_brief

router = APIRouter(prefix="/api/training", tags=["training"])

STAFF = ("trainer", "scheduler", "supervisor")


@router.get("/overview")
def overview(conn=Depends(get_conn), emp=Depends(current_employee)):
    return ts.overview(conn)


@router.post("/showcase")
def showcase(emp=Depends(require_roles(*STAFF))):
    """一键培训演示剧本：重置 -> 完整编排样例弧线 -> 返回汇总与新会话令牌。

    剧本内部会 reseed（清空 sessions），因此为当前操作者补发一个新令牌，
    前端可直接替换本地会话，避免刷新后 401。
    """
    conn = connect()
    try:
        report = ts.run_training_showcase(conn)
        token = secrets.token_urlsafe(32)
        conn.execute(
            "INSERT INTO sessions(token,employee_id,created_clock_min) VALUES(?,?,?)",
            (token, emp["id"], ts.now_min(conn)),
        )
        conn.commit()
        report["token"] = token
        report["employee"] = employee_brief(dict(emp))
        return report
    finally:
        conn.close()


# ---------------------------------------------------------------- 报名 / 学习

@router.post("/enrollments", status_code=201)
def create_enrollment(body: EnrollmentIn, conn=Depends(get_conn), emp=Depends(current_employee)):
    if emp["role"] == "employee" and body.employee_id != emp["id"]:
        from ..deps import error
        raise error(403, "FORBIDDEN", "员工只能为本人报名培训")
    result = ts.create_enrollment(conn, emp, body.model_dump())
    conn.commit()
    return result


@router.post("/learning", status_code=201)
def register_learning(body: LearningIn, conn=Depends(get_conn), emp=Depends(current_employee)):
    result = ts.register_learning(conn, emp, body.model_dump())
    conn.commit()
    return result


@router.post("/learning/{record_id}/confirm")
def confirm_learning(record_id: str, body: MentorConfirmIn, conn=Depends(get_conn),
                     emp=Depends(current_employee)):
    result = ts.confirm_learning(conn, emp, record_id, body.note)
    conn.commit()
    return result


# ---------------------------------------------------------------- 考官资格 / 约考 / 判定

@router.post("/examiner-qualifications", status_code=201)
def create_examiner_qual(body: ExaminerQualIn, conn=Depends(get_conn),
                         emp=Depends(require_roles(*STAFF))):
    result = ts.create_examiner_qualification(conn, emp, body.model_dump())
    conn.commit()
    return result


@router.post("/sessions", status_code=201)
def schedule_exam(body: ExamScheduleIn, conn=Depends(get_conn),
                  emp=Depends(require_roles(*STAFF))):
    result = ts.schedule_exam(conn, emp, body.model_dump())
    conn.commit()
    return result


@router.post("/sessions/{session_id}/result")
def record_result(session_id: str, body: ExamResultIn, conn=Depends(get_conn),
                  emp=Depends(current_employee)):
    result = ts.record_exam_result(conn, emp, session_id, body.model_dump())
    conn.commit()
    return result


# ---------------------------------------------------------------- 标准升级 / 覆盖

@router.post("/standards", status_code=201)
def publish_standard(body: StandardPublishIn, conn=Depends(get_conn),
                     emp=Depends(require_roles("trainer", "scheduler"))):
    result = ts.publish_standard_version(conn, emp, body.model_dump())
    conn.commit()
    return result


@router.post("/standards/{standard_id}/coverage")
def declare_coverage(standard_id: str, body: CoverageIn, conn=Depends(get_conn),
                      emp=Depends(require_roles("trainer", "scheduler"))):
    result = ts.declare_coverage(conn, emp, standard_id,
                                 [it.model_dump() for it in body.items])
    conn.commit()
    return result


@router.post("/standards/upgrade-safety")
def upgrade_safety(conn=Depends(get_conn), emp=Depends(require_roles("trainer", "scheduler"))):
    result = ts.upgrade_safety_standard(conn, emp, "post-kitchen")
    conn.commit()
    return result


# ---------------------------------------------------------------- 复核

@router.post("/examiner-invalidations", status_code=201)
def invalidate_examiner(body: ExaminerInvalidationIn, conn=Depends(get_conn),
                        emp=Depends(require_roles(*STAFF))):
    result = ts.invalidate_examiner_day(conn, emp, body.model_dump())
    conn.commit()
    return result


@router.post("/reviews/{review_id}/resolve")
def resolve_review(review_id: str, body: ReviewResolveIn, conn=Depends(get_conn),
                   emp=Depends(require_roles(*STAFF))):
    result = ts.resolve_review(conn, emp, review_id, body.decision, body.resolution)
    conn.commit()
    return result


# ---------------------------------------------------------------- 查询便捷端点

@router.get("/qualifications")
def list_qualifications(conn=Depends(get_conn), emp=Depends(current_employee)):
    return {"qualifications": ts.overview(conn)["qualifications"]}


@router.get("/affected-shifts")
def affected_shifts(conn=Depends(get_conn), emp=Depends(current_employee)):
    return {"shifts": ts.affected_shifts(conn)}


@router.get("/workload")
def workload(conn=Depends(get_conn), emp=Depends(current_employee)):
    return ts.workload_stats(conn)
