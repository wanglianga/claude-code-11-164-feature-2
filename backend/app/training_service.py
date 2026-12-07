"""岗位带教与资格取得领域服务。

考核组织路线（题目二选一，本系统采用「分模块随学随考」）：
- 培训负责人定义岗位适用标准（版本化）、必需模块、虚构设备操作文本步骤与观察判定条件；
- 学员报名并登记学习，指定导师；导师只确认「学习完成」；
- 每个模块学完即约考，独立考官按文本步骤逐条观察、逐模块判通过/退回；
- 同一人不得同时是该模块的导师与该场次考官；考官本人资格必须覆盖考核时段；
- 岗位资格仅在全部必需模块于「同一适用标准」下都有有效通过证据时激活；
- 补考只新增场次、只处理失败/缺证范围，历史通过与首考失败记录都保留；
- 标准升级新增安全确认时，由负责人逐条声明既有证据能否覆盖；未覆盖者生成补模块；
- 考官事后被确认当日资格无效：其当日已签结果进入复核，不得再用于新的资格激活；
  学习事实保留，且必须定位到其签署的具体场次，而不是停用账号了事。

时间坐标与排班系统一致（锚点 2026-12-07 周一 00:00 = 0 分钟）。
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .db import new_id
from .deps import error
from .serializers import json_dumps
from .timeutil import DAY_MIN, fmt, fmt_full

ENTRY_PREP_MIN = 5  # 考官每次入场准备时间（题目样例口径）

# 模块状态（前端徽章映射）
ST_NOT_STARTED = "not_started"        # 未登记学习
ST_REGISTERED = "learning_registered"  # 学习已登记，待导师确认
ST_LEARNED = "learned"               # 导师已确认学完，尚未约考/无有效结果
ST_SCHEDULED = "scheduled"            # 已约考待录入
ST_FAILED = "failed"                 # 最近一次考核退回，需补学补考
ST_REVIEW = "review"                 # 通过证据因考官资格问题进入复核
ST_PASSED = "passed"                 # 有效通过


# ---------------------------------------------------------------- 基础辅助

def now_min(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT now_min FROM clock_state WHERE id=1").fetchone()
    return int(row["now_min"]) if row else 0


def set_now(conn: sqlite3.Connection, t: int) -> None:
    conn.execute("UPDATE clock_state SET now_min=? WHERE id=1", (max(0, int(t)),))


def add_event(
    conn: sqlite3.Connection,
    *,
    type_: str,
    message: str,
    actor: dict[str, Any] | None = None,
    clock_min: int | None = None,
    payload: dict[str, Any] | None = None,
) -> str:
    op = new_id("op-")
    t = clock_min if clock_min is not None else now_min(conn)
    conn.execute(
        "INSERT INTO audit_events(id,operation_id,clock_min,actor_id,actor_name,type,"
        "request_id,shift_id,message,payload_json) VALUES(?,?,?,?,?,?,NULL,NULL,?,?)",
        (new_id("ev-"), op, t, actor.get("id") if actor else None,
         actor.get("name", "") if actor else "系统", type_, message,
         json_dumps(payload or {})),
    )
    return op


def emp_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    return {r["id"]: dict(r) for r in conn.execute("SELECT * FROM employees")}


def post_map(conn: sqlite3.Connection) -> dict[str, dict[str, Any]]:
    return {r["id"]: dict(r) for r in conn.execute("SELECT * FROM posts")}


def emp_brief(e: dict[str, Any] | None) -> dict[str, Any] | None:
    if not e:
        return None
    return {"id": e["id"], "employee_no": e["employee_no"], "name": e["name"], "role": e["role"]}


# ---------------------------------------------------------------- 标准/模块序列化

def standard_dict(conn: sqlite3.Connection, row: sqlite3.Row | dict[str, Any],
                  maps: dict[str, Any] | None = None, *, with_steps: bool = True) -> dict[str, Any]:
    d = dict(row)
    maps = maps or {"employees": emp_map(conn), "posts": post_map(conn)}
    modules = []
    for m in conn.execute(
        "SELECT * FROM training_modules WHERE standard_id=? ORDER BY seq,rowid", (d["id"],)
    ):
        md = dict(m)
        steps = []
        if with_steps:
            for s in conn.execute(
                "SELECT * FROM training_steps WHERE module_id=? ORDER BY seq,rowid", (md["id"],)
            ):
                sd = dict(s)
                steps.append({
                    "id": sd["id"], "seq": sd["seq"], "instruction": sd["instruction"],
                    "observation": sd["observation"], "criterion": sd["criterion"],
                    "critical": bool(sd["critical"]),
                })
        modules.append({
            "id": md["id"], "module_key": md["module_key"], "seq": md["seq"],
            "code": md["code"], "title": md["title"],
            "learn_minutes": md["learn_minutes"], "exam_minutes": md["exam_minutes"],
            "is_new_in_version": bool(md["is_new_in_version"]), "steps": steps,
        })
    coverage = [dict(c) for c in conn.execute(
        "SELECT * FROM standard_coverage WHERE new_standard_id=? ORDER BY module_key", (d["id"],)
    )]
    pub = maps["employees"].get(d.get("published_by") or "")
    return {
        "id": d["id"], "post_id": d["post_id"],
        "post_name": maps["posts"].get(d["post_id"], {}).get("name", d["post_id"]),
        "code": d["code"], "version": d["version"], "status": d["status"],
        "title": d["title"], "change_note": d["change_note"],
        "published_by": d.get("published_by"),
        "published_by_name": pub["name"] if pub else None,
        "created_clock_min": d["created_clock_min"],
        "published_clock_min": d.get("published_clock_min"),
        "published_text": fmt_full(d["published_clock_min"]) if d.get("published_clock_min") else None,
        "modules": modules,
        "coverage": [{
            "id": c["id"], "module_key": c["module_key"],
            "source_standard_id": c["source_standard_id"],
            "source_standard_version": conn.execute(
                "SELECT version FROM training_standards WHERE id=?", (c["source_standard_id"],)
            ).fetchone()[0],
            "source_module_key": c["source_module_key"],
            "covered": bool(c["covered"]), "rationale": c["rationale"],
            "decided_by": c["decided_by"],
            "decided_by_name": maps["employees"].get(c["decided_by"], {}).get("name") if c["decided_by"] else None,
            "decided_clock_min": c["decided_clock_min"],
            "decided_text": fmt_full(c["decided_clock_min"]),
        } for c in coverage],
    }


def active_standard(conn: sqlite3.Connection, post_id: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM training_standards WHERE post_id=? AND status='active' "
        "ORDER BY version DESC LIMIT 1", (post_id,)
    ).fetchone()


def module_by_key(conn: sqlite3.Connection, standard_id: str, module_key: str) -> sqlite3.Row | None:
    return conn.execute(
        "SELECT * FROM training_modules WHERE standard_id=? AND module_key=?",
        (standard_id, module_key),
    ).fetchone()


# ---------------------------------------------------------------- 资格计算引擎

def _latest_sessions_for_key(conn: sqlite3.Connection, employee_id: str, module_key: str):
    return conn.execute(
        "SELECT rowid AS _rowid, * FROM exam_sessions WHERE employee_id=? AND module_key=? "
        "AND status='completed' ORDER BY result_clock_min DESC, rowid DESC",
        (employee_id, module_key),
    ).fetchall()


def module_state(
    conn: sqlite3.Connection,
    employee_id: str,
    standard: sqlite3.Row | dict[str, Any],
    module: sqlite3.Row | dict[str, Any],
    coverage_row: sqlite3.Row | dict[str, Any] | None = None,
) -> dict[str, Any]:
    """计算某员工在某标准的某个必需模块上的真实状态（全部从记录算出）。"""
    std = dict(standard)
    m = dict(module)
    key = m["module_key"]
    sources: list[tuple[str, str]] = [(std["id"], key)]
    cov = dict(coverage_row) if coverage_row is not None else None
    coverage_info = None
    if cov is not None:
        coverage_info = {
            "covered": bool(cov["covered"]),
            "source_standard_id": cov["source_standard_id"],
            "source_module_key": cov["source_module_key"],
            "rationale": cov["rationale"],
        }
        if cov["covered"]:
            sources.append((cov["source_standard_id"], cov["source_module_key"]))

    # 收集可作为本模块证据的通过场次（标准/模块键匹配）
    pass_rows: list[sqlite3.Row] = []
    for s in _latest_sessions_for_key(conn, employee_id, key):
        if (s["standard_id"], s["module_key"]) in sources and s["verdict"] == "pass":
            pass_rows.append(s)
    # 覆盖映射可能指向不同 module_key（本剧本键相同，仍完整支持）
    if cov is not None and cov["covered"] and cov["source_module_key"] != key:
        for s in _latest_sessions_for_key(conn, employee_id, cov["source_module_key"]):
            if s["standard_id"] == cov["source_standard_id"] and s["verdict"] == "pass":
                pass_rows.append(s)
    pass_rows.sort(key=lambda r: (int(r["result_clock_min"] or 0), r["_rowid"]), reverse=True)

    valid_pass = next((s for s in pass_rows if s["evidence_status"] == "valid"), None)
    review_pass = next((s for s in pass_rows if s["evidence_status"] == "under_review"), None)
    voided_only = bool(pass_rows) and valid_pass is None and review_pass is None

    evidence = None
    state = ST_NOT_STARTED
    if valid_pass is not None:
        state = ST_PASSED
        evidence = _evidence_ref(conn, valid_pass)
    elif review_pass is not None:
        state = ST_REVIEW
        evidence = _evidence_ref(conn, review_pass)
    else:
        # 看该模块键最近一次考核（含退回）与学习事实
        latest_any = conn.execute(
            "SELECT * FROM exam_sessions WHERE employee_id=? AND module_key=? "
            "ORDER BY COALESCE(result_clock_min, created_clock_min) DESC, rowid DESC LIMIT 1",
            (employee_id, key),
        ).fetchone()
        if latest_any is not None and latest_any["status"] == "completed" and latest_any["verdict"] == "return":
            state = ST_FAILED
        elif latest_any is not None and latest_any["status"] == "scheduled":
            state = ST_SCHEDULED
        else:
            lr = conn.execute(
                "SELECT * FROM learning_records WHERE employee_id=? AND module_key=? "
                "ORDER BY COALESCE(mentor_confirmed_clock_min, completed_clock_min) DESC, rowid DESC LIMIT 1",
                (employee_id, key),
            ).fetchone()
            if lr is not None and lr["status"] == "confirmed":
                state = ST_LEARNED
            elif lr is not None:
                state = ST_REGISTERED

    latest_learning = conn.execute(
        "SELECT * FROM learning_records WHERE employee_id=? AND module_key=? "
        "ORDER BY rowid DESC LIMIT 1", (employee_id, key),
    ).fetchone()
    latest_attempt = conn.execute(
        "SELECT * FROM exam_sessions WHERE employee_id=? AND module_key=? "
        "ORDER BY created_clock_min DESC, rowid DESC LIMIT 1", (employee_id, key),
    ).fetchone()
    return {
        "module_key": key, "module_id": m["id"], "seq": m["seq"], "code": m["code"],
        "title": m["title"], "learn_minutes": m["learn_minutes"], "exam_minutes": m["exam_minutes"],
        "is_new_in_version": bool(m["is_new_in_version"]),
        "state": state,
        "state_label": STATE_LABEL[state],
        "evidence": evidence,
        "coverage": coverage_info,
        "voided_only": voided_only,
        "latest_learning": _learning_brief(latest_learning),
        "latest_attempt": _session_brief(conn, latest_attempt) if latest_attempt else None,
        "makeup_needed": state != ST_PASSED,
    }


STATE_LABEL = {
    ST_NOT_STARTED: "未开始",
    ST_REGISTERED: "学习已登记·待导师确认",
    ST_LEARNED: "学习完成·待约考",
    ST_SCHEDULED: "已约考·待考核",
    ST_FAILED: "首考/最近考核退回·需补学补考",
    ST_REVIEW: "通过证据复核中·暂不可用",
    ST_PASSED: "有效通过",
}


def _evidence_ref(conn: sqlite3.Connection, s: sqlite3.Row) -> dict[str, Any]:
    ex = conn.execute("SELECT name FROM employees WHERE id=?", (s["examiner_id"],)).fetchone()
    std = conn.execute("SELECT version FROM training_standards WHERE id=?", (s["standard_id"],)).fetchone()
    return {
        "session_id": s["id"], "code": s["code"], "verdict": s["verdict"],
        "evidence_status": s["evidence_status"],
        "examiner_id": s["examiner_id"], "examiner_name": ex["name"] if ex else s["examiner_id"],
        "decided_clock_min": s["result_clock_min"],
        "decided_text": fmt_full(s["result_clock_min"]) if s["result_clock_min"] else None,
        "standard_id": s["standard_id"], "standard_version": std["version"] if std else None,
        "attempt_no": s["attempt_no"], "round_kind": s["round_kind"],
    }


def _learning_brief(r: sqlite3.Row | None) -> dict[str, Any] | None:
    if r is None:
        return None
    return {
        "id": r["id"], "kind": r["kind"], "duration_minutes": r["duration_minutes"],
        "completed_clock_min": r["completed_clock_min"],
        "completed_text": fmt_full(r["completed_clock_min"]),
        "mentor_id": r["mentor_id"], "status": r["status"],
        "mentor_confirmed_clock_min": r["mentor_confirmed_clock_min"],
        "mentor_confirmed_text": fmt_full(r["mentor_confirmed_clock_min"])
        if r["mentor_confirmed_clock_min"] else None,
        "note": r["note"],
    }


def _session_brief(conn: sqlite3.Connection, s: sqlite3.Row | None) -> dict[str, Any] | None:
    if s is None:
        return None
    d = dict(s)
    ex = conn.execute("SELECT name FROM employees WHERE id=?", (d["examiner_id"],)).fetchone()
    stu = conn.execute("SELECT name FROM employees WHERE id=?", (d["employee_id"],)).fetchone()
    return {
        "id": d["id"], "code": d["code"], "module_key": d["module_key"],
        "employee_id": d["employee_id"], "employee_name": stu["name"] if stu else d["employee_id"],
        "examiner_id": d["examiner_id"], "examiner_name": ex["name"] if ex else d["examiner_id"],
        "scheduled_start_min": d["scheduled_start_min"],
        "scheduled_text": fmt_full(d["scheduled_start_min"]),
        "day_index": d["scheduled_start_min"] // DAY_MIN,
        "exam_duration_min": d["exam_duration_min"], "prep_minutes": d["prep_minutes"],
        "entry_minutes": int(d["exam_duration_min"]) + int(d["prep_minutes"]),
        "status": d["status"], "verdict": d["verdict"],
        "evidence_status": d["evidence_status"], "attempt_no": d["attempt_no"],
        "round_kind": d["round_kind"], "result_clock_min": d["result_clock_min"],
        "result_text": fmt_full(d["result_clock_min"]) if d["result_clock_min"] else None,
        "return_reason": d["return_reason"],
    }


def readiness_for_standard(
    conn: sqlite3.Connection, employee_id: str, post_id: str, standard: sqlite3.Row | dict[str, Any]
) -> dict[str, Any]:
    """某员工对某标准的完整就绪度：逐模块状态 + 是否可激活资格 + 依据。"""
    std = dict(standard)
    cov_rows = {c["module_key"]: c for c in conn.execute(
        "SELECT * FROM standard_coverage WHERE new_standard_id=?", (std["id"],))}
    modules = [dict(m) for m in conn.execute(
        "SELECT * FROM training_modules WHERE standard_id=? ORDER BY seq,rowid", (std["id"],))]
    states = [module_state(conn, employee_id, std, m, cov_rows.get(m["module_key"])) for m in modules]
    missing = [s["module_key"] for s in states if s["state"] == ST_NOT_STARTED]
    failed = [s["module_key"] for s in states if s["state"] == ST_FAILED]
    review = [s["module_key"] for s in states if s["state"] == ST_REVIEW]
    scheduled = [s["module_key"] for s in states if s["state"] == ST_SCHEDULED]
    learned = [s["module_key"] for s in states if s["state"] in (ST_LEARNED, ST_REGISTERED)]
    passed = [s["module_key"] for s in states if s["state"] == ST_PASSED]
    ready = not missing and not failed and not review and not scheduled and not learned and len(passed) == len(states)
    basis = []
    for s in states:
        if s["evidence"]:
            e = s["evidence"]
            basis.append(
                f"{s['code']} {s['title']}：{e['decided_text']} 考官 {e['examiner_name']} 判通过"
                f"（{e['code']}，第{e['attempt_no']}次，标准 v{e['standard_version']}，证据 {e['evidence_status']}）"
            )
        elif s["state"] == ST_FAILED and s["latest_attempt"]:
            a = s["latest_attempt"]
            basis.append(f"{s['code']} {s['title']}：最近考核 {a['code']} 被退回（{a['return_reason'] or '观察项不达标'}），原通过不存在")
        elif s["state"] == ST_REVIEW and s["evidence"]:
            e = s["evidence"]
            basis.append(f"{s['code']} {s['title']}：{e['code']} 的通过证据因考官资格问题进入复核，暂不能用于资格")
        elif s["coverage"] and not s["coverage"]["covered"]:
            basis.append(f"{s['code']} {s['title']}：新标准新增要求，负责人声明无既有证据可覆盖，需学习考核")
        else:
            basis.append(f"{s['code']} {s['title']}：尚无有效通过证据（状态 {s['state_label']}）")
    return {
        "employee_id": employee_id, "post_id": post_id,
        "standard_id": std["id"], "standard_version": std["version"], "standard_status": std["status"],
        "modules": states, "ready": ready,
        "passed_keys": passed, "missing_keys": missing, "failed_keys": failed,
        "review_keys": review, "scheduled_keys": scheduled, "learning_keys": learned,
        "makeup_keys": [s["module_key"] for s in states if s["makeup_needed"]],
        "basis": basis,
    }


def current_readiness(conn: sqlite3.Connection, employee_id: str, post_id: str) -> dict[str, Any] | None:
    std = active_standard(conn, post_id)
    if std is None:
        return None
    return readiness_for_standard(conn, employee_id, post_id, std)


def has_training_footprint(conn: sqlite3.Connection, employee_id: str, post_id: str) -> bool:
    """该员工-岗位是否已进入培训体系（报名/学习/考核/资格任一记录）。"""
    return conn.execute(
        "SELECT 1 FROM training_enrollments WHERE employee_id=? AND post_id=? LIMIT 1",
        (employee_id, post_id),
    ).fetchone() is not None or conn.execute(
        "SELECT 1 FROM exam_sessions WHERE employee_id=? AND post_id=? LIMIT 1",
        (employee_id, post_id),
    ).fetchone() is not None or conn.execute(
        "SELECT 1 FROM qualifications WHERE employee_id=? AND post_id=? LIMIT 1",
        (employee_id, post_id),
    ).fetchone() is not None


def qual_gate_map(conn: sqlite3.Connection) -> dict[tuple[str, str], dict[str, Any]]:
    """排班规则闸门：只覆盖已进入培训体系的 (员工,岗位)。"""
    gate: dict[tuple[str, str], dict[str, Any]] = {}
    pairs = conn.execute(
        "SELECT DISTINCT employee_id, post_id FROM training_enrollments "
        "UNION SELECT DISTINCT employee_id, post_id FROM exam_sessions "
        "UNION SELECT DISTINCT employee_id, post_id FROM qualifications"
    ).fetchall()
    for r in pairs:
        eid, pid = r["employee_id"], r["post_id"]
        std = active_standard(conn, pid)
        if std is None:
            continue
        readiness = readiness_for_standard(conn, eid, pid, std)
        names = emp_map(conn)
        ename = names.get(eid, {}).get("name", eid)
        pname = post_map(conn).get(pid, {}).get("name", pid)
        if readiness["ready"]:
            gate[(eid, pid)] = {"ready": True, "standard_id": std["id"]}
        else:
            parts = []
            if readiness["review_keys"]:
                parts.append("证据复核中：" + "、".join(readiness["review_keys"]))
            if readiness["failed_keys"]:
                parts.append("考核退回待补考：" + "、".join(readiness["failed_keys"]))
            if readiness["missing_keys"]:
                parts.append("缺必需模块：" + "、".join(readiness["missing_keys"]))
            if readiness["learning_keys"] or readiness["scheduled_keys"]:
                parts.append("学习/考核未完成：" + "、".join(
                    readiness["learning_keys"] + readiness["scheduled_keys"]))
            gate[(eid, pid)] = {
                "ready": False,
                "standard_id": std["id"],
                "message": f"{ename} 对 {pname} 的岗位资格未在当前适用标准 v{std['version']} 下全部通过"
                           f"（{'；'.join(parts) or '模块未齐'}），不能独立顶全岗",
                "missing_keys": readiness["missing_keys"],
                "failed_keys": readiness["failed_keys"],
                "review_keys": readiness["review_keys"],
                "basis": readiness["basis"],
            }
    return gate


# ---------------------------------------------------------------- 资格激活

def evaluate_and_activate(
    conn: sqlite3.Connection, employee_id: str, post_id: str, standard_id: str, now: int
) -> dict[str, Any] | None:
    """某场次通过后，若该标准仍为适用标准且模块齐套有效，则激活/恢复资格。"""
    std = conn.execute("SELECT * FROM training_standards WHERE id=?", (standard_id,)).fetchone()
    if std is None or std["status"] != "active":
        return None
    readiness = readiness_for_standard(conn, employee_id, post_id, std)
    if not readiness["ready"]:
        return None
    evidence = {}
    for s in readiness["modules"]:
        if s["evidence"]:
            evidence[s["module_key"]] = s["evidence"]
    existing = conn.execute(
        "SELECT * FROM qualifications WHERE employee_id=? AND post_id=? AND standard_id=?",
        (employee_id, post_id, standard_id),
    ).fetchone()
    if existing is None:
        qid = new_id("qf-")
        emp_row = emp_map(conn).get(employee_id, {})
        emp_no = emp_row.get("employee_no") or employee_id[-3:]
        code = f"QF-{emp_no}-{post_id.replace('post-', '').upper()}-V{std['version']}"
        conn.execute(
            "INSERT INTO qualifications(id,code,employee_id,post_id,standard_id,status,"
            "activated_clock_min,evidence_json,review_id,note) VALUES(?,?,?,?,?,'active',?,?,'',?)",
            (qid, code, employee_id, post_id, standard_id, now, json_dumps(evidence),
             "全部必需模块在同一适用标准下有效通过，逐模块证据积累后激活"),
        )
        add_event(conn, type_="training.qualification_activated",
                  message=f"岗位资格 {code} 生效：{emp_map(conn).get(employee_id, {}).get('name', employee_id)} "
                          f"在 {dict(post_map(conn)).get(post_id, {}).get('name', post_id)} 标准 v{std['version']} "
                          f"下 {len(evidence)} 个必需模块全部有效通过（激活时刻坐标 {now}）",
                  clock_min=now, payload={"code": code, "standard_id": standard_id,
                                           "modules": list(evidence.keys())})
        return qualification_dict(conn, conn.execute(
            "SELECT * FROM qualifications WHERE id=?", (qid,)).fetchone())
    # 已存在（例如复核维持后恢复）：回到 active 并刷新证据
    conn.execute(
        "UPDATE qualifications SET status='active', evidence_json=?, review_id=NULL, note=? WHERE id=?",
        (json_dumps(evidence), "证据复核后恢复有效，资格继续可用", existing["id"]),
    )
    add_event(conn, type_="training.qualification_restored",
              message=f"岗位资格 {existing['code']} 经复核恢复有效", clock_min=now,
              payload={"qualification_id": existing["id"]})
    return qualification_dict(conn, conn.execute(
        "SELECT * FROM qualifications WHERE id=?", (existing["id"],)).fetchone())


def qualification_dict(conn: sqlite3.Connection, row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    maps = {"employees": emp_map(conn), "posts": post_map(conn)}
    emp = maps["employees"].get(d["employee_id"])
    post = maps["posts"].get(d["post_id"])
    std = conn.execute("SELECT * FROM training_standards WHERE id=?", (d["standard_id"],)).fetchone()
    try:
        evidence = json.loads(d.get("evidence_json") or "{}")
    except json.JSONDecodeError:
        evidence = {}
    current = current_readiness(conn, d["employee_id"], d["post_id"])
    return {
        "id": d["id"], "code": d["code"],
        "employee_id": d["employee_id"],
        "employee_name": emp["name"] if emp else d["employee_id"],
        "employee_no": emp["employee_no"] if emp else None,
        "post_id": d["post_id"], "post_name": post["name"] if post else d["post_id"],
        "standard_id": d["standard_id"],
        "standard_version": std["version"] if std else None,
        "standard_status": std["status"] if std else None,
        "status": d["status"],
        "activated_clock_min": d["activated_clock_min"],
        "activated_text": fmt_full(d["activated_clock_min"]),
        "evidence": evidence,
        "review_id": d.get("review_id"), "note": d.get("note", ""),
        "current_readiness": current,
    }


# ---------------------------------------------------------------- 报名 / 学习

def create_enrollment(conn: sqlite3.Connection, actor: dict[str, Any], body: dict[str, Any],
                      now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    eid = body["employee_id"]
    pid = body["post_id"]
    if not conn.execute("SELECT 1 FROM employees WHERE id=? AND active=1", (eid,)).fetchone():
        raise error(404, "EMPLOYEE_NOT_FOUND", "学员不存在或已停用")
    if not conn.execute("SELECT 1 FROM posts WHERE id=?", (pid,)).fetchone():
        raise error(404, "POST_NOT_FOUND", "岗位不存在")
    if active_standard(conn, pid) is None:
        raise error(422, "NO_STANDARD", "该岗位还没有发布适用培训标准，无法报名")
    existing = conn.execute(
        "SELECT * FROM training_enrollments WHERE employee_id=? AND post_id=?", (eid, pid)
    ).fetchone()
    if existing:
        if existing["status"] == "active":
            return {"enrollment": enrollment_dict(conn, existing), "already": True}
        conn.execute("UPDATE training_enrollments SET status='active', enrolled_clock_min=?, "
                     "enrolled_by=?, note=? WHERE id=?",
                     (now, actor.get("id"), body.get("note", ""), existing["id"]))
        row = conn.execute("SELECT * FROM training_enrollments WHERE id=?", (existing["id"],)).fetchone()
        return {"enrollment": enrollment_dict(conn, row), "already": False, "reopened": True}
    eid_row = new_id("en-")
    conn.execute(
        "INSERT INTO training_enrollments(id,employee_id,post_id,status,enrolled_by,"
        "enrolled_clock_min,note) VALUES(?,?,?, 'active',?,?,?)",
        (eid_row, eid, pid, actor.get("id"), now, body.get("note", "")),
    )
    add_event(conn, type_="training.enrolled", actor=actor, clock_min=now,
              message=f"{actor['name']} 为 {emp_map(conn).get(eid, {}).get('name', eid)} 登记 "
                      f"{post_map(conn).get(pid, {}).get('name', pid)} 岗位带教报名",
              payload={"enrollment_id": eid_row, "employee_id": eid, "post_id": pid})
    return {"enrollment": enrollment_dict(
        conn, conn.execute("SELECT * FROM training_enrollments WHERE id=?", (eid_row,)).fetchone()),
        "already": False}


def enrollment_dict(conn: sqlite3.Connection, row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(row)
    maps = {"employees": emp_map(conn), "posts": post_map(conn)}
    emp = maps["employees"].get(d["employee_id"])
    post = maps["posts"].get(d["post_id"])
    std = active_standard(conn, d["post_id"])
    readiness = readiness_for_standard(conn, d["employee_id"], d["post_id"], std) if std else None
    learning = [dict(r) for r in conn.execute(
        "SELECT * FROM learning_records WHERE enrollment_id=? ORDER BY rowid", (d["id"],))]
    sessions = [_session_brief(conn, s) for s in conn.execute(
        "SELECT * FROM exam_sessions WHERE enrollment_id=? ORDER BY created_clock_min,rowid", (d["id"],))]
    return {
        "id": d["id"], "employee_id": d["employee_id"],
        "employee_name": emp["name"] if emp else d["employee_id"],
        "employee_no": emp["employee_no"] if emp else None,
        "post_id": d["post_id"], "post_name": post["name"] if post else d["post_id"],
        "status": d["status"], "note": d["note"],
        "enrolled_clock_min": d["enrolled_clock_min"],
        "enrolled_text": fmt_full(d["enrolled_clock_min"]),
        "active_standard_id": std["id"] if std else None,
        "active_standard_version": std["version"] if std else None,
        "readiness": readiness,
        "learning_records": [_learning_brief(r) | {"id": r["id"], "mentor_id": r["mentor_id"],
                                                   "standard_id": r["standard_id"]} for r in learning],
        "sessions": sessions,
    }


def register_learning(conn: sqlite3.Connection, actor: dict[str, Any], body: dict[str, Any],
                      now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    enr = _load_enrollment(conn, body.get("enrollment_id"), body.get("employee_id"), body.get("post_id"))
    eid, pid = enr["employee_id"], enr["post_id"]
    if actor["role"] == "employee" and actor["id"] != eid:
        raise error(403, "FORBIDDEN", "学员只能登记本人的学习")
    key = body["module_key"]
    std = active_standard(conn, pid)
    if std is None:
        raise error(422, "NO_STANDARD", "岗位当前没有适用标准")
    mod = module_by_key(conn, std["id"], key)
    if mod is None:
        raise error(404, "MODULE_NOT_FOUND", f"当前适用标准 v{std['version']} 不含模块 {key}")
    mentor_id = body.get("mentor_id")
    if not mentor_id or not conn.execute(
        "SELECT 1 FROM employees WHERE id=? AND active=1", (mentor_id,)).fetchone():
        raise error(422, "MENTOR_REQUIRED", "必须指定带教导师（导师只确认学习完成）")
    kind = body.get("kind", "initial")
    if kind not in ("initial", "remedial"):
        raise error(422, "BAD_KIND", "学习类型必须是 initial（初学）或 remedial（补学）")
    duration = int(body.get("duration_minutes") or mod["learn_minutes"])
    completed = int(body.get("completed_clock_min") or now)
    lid = new_id("lr-")
    conn.execute(
        "INSERT INTO learning_records(id,enrollment_id,employee_id,post_id,module_key,standard_id,"
        "kind,duration_minutes,completed_clock_min,mentor_id,status,note,created_clock_min) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,'registered',?,?)",
        (lid, enr["id"], eid, pid, key, std["id"], kind, duration, completed, mentor_id,
         body.get("note", ""), now),
    )
    add_event(conn, type_="training.learning_registered", actor=actor, clock_min=now,
              message=f"{emp_map(conn).get(eid, {}).get('name', eid)} 登记 {mod['code']}《{mod['title']}》"
                      f"{'补学' if kind == 'remedial' else '初学'} {duration} 分钟，"
                      f"完成于 {fmt_full(completed)}，待导师 {emp_map(conn).get(mentor_id, {}).get('name', mentor_id)} 确认",
              payload={"learning_id": lid, "module_key": key, "kind": kind, "mentor_id": mentor_id})
    row = conn.execute("SELECT * FROM learning_records WHERE id=?", (lid,)).fetchone()
    return {"learning": _learning_detail(conn, row)}


def _learning_detail(conn: sqlite3.Connection, r: sqlite3.Row) -> dict[str, Any]:
    d = dict(r)
    maps = emp_map(conn)
    mentor = maps.get(d["mentor_id"])
    student = maps.get(d["employee_id"])
    mod = conn.execute(
        "SELECT title,code FROM training_modules WHERE standard_id=? AND module_key=?",
        (d["standard_id"], d["module_key"]),
    ).fetchone()
    return {
        "id": d["id"], "enrollment_id": d["enrollment_id"],
        "employee_id": d["employee_id"], "employee_name": student["name"] if student else d["employee_id"],
        "module_key": d["module_key"],
        "module_code": mod["code"] if mod else d["module_key"],
        "module_title": mod["title"] if mod else d["module_key"],
        "standard_id": d["standard_id"], "kind": d["kind"],
        "duration_minutes": d["duration_minutes"],
        "completed_clock_min": d["completed_clock_min"], "completed_text": fmt_full(d["completed_clock_min"]),
        "mentor_id": d["mentor_id"], "mentor_name": mentor["name"] if mentor else d["mentor_id"],
        "status": d["status"],
        "mentor_confirmed_clock_min": d["mentor_confirmed_clock_min"],
        "mentor_confirmed_text": fmt_full(d["mentor_confirmed_clock_min"])
        if d["mentor_confirmed_clock_min"] else None,
        "note": d["note"],
    }


def confirm_learning(conn: sqlite3.Connection, actor: dict[str, Any], record_id: str,
                     note: str = "", now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    r = conn.execute("SELECT * FROM learning_records WHERE id=?", (record_id,)).fetchone()
    if r is None:
        raise error(404, "LEARNING_NOT_FOUND", "学习登记不存在")
    if actor["id"] != r["mentor_id"]:
        raise error(403, "NOT_THE_MENTOR",
                    f"只有指定导师 {emp_map(conn).get(r['mentor_id'], {}).get('name', r['mentor_id'])} "
                    "可以确认该学习完成；培训负责人/考官不能替代导师确认")
    if r["status"] == "confirmed":
        return {"learning": _learning_detail(conn, r), "idempotent": True}
    conn.execute(
        "UPDATE learning_records SET status='confirmed', mentor_confirmed_clock_min=?, "
        "note=CASE WHEN ?<>'' THEN ? ELSE note END WHERE id=?",
        (now, note, note, record_id),
    )
    add_event(conn, type_="training.learning_confirmed", actor=actor, clock_min=now,
              message=f"导师 {actor['name']} 确认 {emp_map(conn).get(r['employee_id'], {}).get('name', r['employee_id'])} "
                      f"模块 {r['module_key']} 学习完成（仅确认学习事实，不构成实操判定）",
              payload={"learning_id": record_id, "module_key": r["module_key"]})
    return {"learning": _learning_detail(conn, conn.execute(
        "SELECT * FROM learning_records WHERE id=?", (record_id,)).fetchone())}


def _load_enrollment(conn: sqlite3.Connection, enrollment_id: str | None,
                     employee_id: str | None, post_id: str | None) -> sqlite3.Row:
    if enrollment_id:
        enr = conn.execute("SELECT * FROM training_enrollments WHERE id=?", (enrollment_id,)).fetchone()
        if enr is None:
            raise error(404, "ENROLLMENT_NOT_FOUND", "报名记录不存在")
        if enr["status"] != "active":
            raise error(409, "ENROLLMENT_CLOSED", "该报名已关闭")
        return enr
    if not employee_id or not post_id:
        raise error(422, "MISSING_ENROLLMENT", "必须提供 enrollment_id 或 employee_id+post_id")
    enr = conn.execute(
        "SELECT * FROM training_enrollments WHERE employee_id=? AND post_id=? AND status='active'",
        (employee_id, post_id),
    ).fetchone()
    if enr is None:
        raise error(404, "ENROLLMENT_NOT_FOUND", "该员工尚未报名此岗位培训")
    return enr


# ---------------------------------------------------------------- 考官资格与约考

def create_examiner_qualification(conn: sqlite3.Connection, actor: dict[str, Any], body: dict[str, Any],
                                  now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    eid, pid = body["employee_id"], body["post_id"]
    if not conn.execute("SELECT 1 FROM employees WHERE id=? AND active=1", (eid,)).fetchone():
        raise error(404, "EMPLOYEE_NOT_FOUND", "考官不存在")
    if not conn.execute("SELECT 1 FROM posts WHERE id=?", (pid,)).fetchone():
        raise error(404, "POST_NOT_FOUND", "岗位不存在")
    vf = int(body["valid_from_min"])
    vt = body.get("valid_to_min")
    vt = int(vt) if vt is not None else None
    if vt is not None and vt < vf:
        raise error(422, "BAD_INTERVAL", "考官资格失效时间不能早于生效时间")
    qid = new_id("eq-")
    std_id = body.get("standard_id")
    conn.execute(
        "INSERT INTO examiner_qualifications(id,employee_id,post_id,standard_id,valid_from_min,"
        "valid_to_min,status,note,created_clock_min) VALUES(?,?,?,?,?,?,'active',?,?)",
        (qid, eid, pid, std_id, vf, vt, body.get("note", ""), now),
    )
    add_event(conn, type_="training.examiner_qual_added", actor=actor, clock_min=now,
              message=f"{actor['name']} 登记考官 {emp_map(conn).get(eid, {}).get('name', eid)} "
                      f"对 {post_map(conn).get(pid, {}).get('name', pid)} 的考核资格 "
                      f"{fmt(vf)}–{fmt(vt) if vt is not None else '长期'}",
              payload={"qualification_id": qid})
    return examiner_qual_dict(conn, conn.execute(
        "SELECT * FROM examiner_qualifications WHERE id=?", (qid,)).fetchone())


def examiner_qual_dict(conn: sqlite3.Connection, r: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(r)
    maps = emp_map(conn)
    emp = maps.get(d["employee_id"])
    post = post_map(conn).get(d["post_id"])
    std = conn.execute("SELECT version FROM training_standards WHERE id=?", (d.get("standard_id"),)).fetchone() \
        if d.get("standard_id") else None
    return {
        "id": d["id"], "employee_id": d["employee_id"],
        "employee_name": emp["name"] if emp else d["employee_id"],
        "employee_no": emp["employee_no"] if emp else None,
        "post_id": d["post_id"], "post_name": post["name"] if post else d["post_id"],
        "standard_id": d.get("standard_id"), "standard_version": std["version"] if std else None,
        "valid_from_min": d["valid_from_min"], "valid_to_min": d["valid_to_min"],
        "valid_from_text": fmt(d["valid_from_min"]),
        "valid_to_text": fmt(d["valid_to_min"]) if d.get("valid_to_min") is not None else "长期有效",
        "status": d["status"], "invalid_reason": d.get("invalid_reason", ""),
        "note": d.get("note", ""), "created_clock_min": d["created_clock_min"],
    }


def _examiner_covers(conn: sqlite3.Connection, examiner_id: str, post_id: str,
                     standard_id: str, at_min: int) -> sqlite3.Row | None:
    """考官在 at_min 时刻是否持有覆盖该岗位/标准时段的有效资格。"""
    rows = conn.execute(
        "SELECT * FROM examiner_qualifications WHERE employee_id=? AND post_id=? AND status='active'",
        (examiner_id, post_id),
    ).fetchall()
    for q in rows:
        if q["standard_id"] is not None and q["standard_id"] != standard_id:
            continue
        if int(q["valid_from_min"]) <= at_min and (
            q["valid_to_min"] is None or int(q["valid_to_min"]) >= at_min
        ):
            return q
    return None


def schedule_exam(conn: sqlite3.Connection, actor: dict[str, Any], body: dict[str, Any],
                  now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    enr = _load_enrollment(conn, body.get("enrollment_id"), body.get("employee_id"), body.get("post_id"))
    eid, pid = enr["employee_id"], enr["post_id"]
    key = body["module_key"]
    std = active_standard(conn, pid)
    if std is None:
        raise error(422, "NO_STANDARD", "岗位当前没有适用标准")
    mod = module_by_key(conn, std["id"], key)
    if mod is None:
        raise error(404, "MODULE_NOT_FOUND", f"当前适用标准 v{std['version']} 不含模块 {key}")
    examiner_id = body["examiner_id"]
    examiner = conn.execute("SELECT * FROM employees WHERE id=? AND active=1", (examiner_id,)).fetchone()
    if examiner is None:
        raise error(404, "EXAMINER_NOT_FOUND", "考官不存在或已停用")
    scheduled_start = int(body["scheduled_start_min"])
    day_index = scheduled_start // DAY_MIN
    # 门禁 1：考官本人资格覆盖考核时段
    if _examiner_covers(conn, examiner_id, pid, std["id"], scheduled_start) is None:
        qs = [examiner_qual_dict(conn, q) for q in conn.execute(
            "SELECT * FROM examiner_qualifications WHERE employee_id=? AND post_id=?",
            (examiner_id, pid))]
        raise error(422, "EXAMINER_NOT_QUALIFIED",
                    f"考官 {examiner['name']} 在 {fmt_full(scheduled_start)} 没有覆盖 {post_map(conn)[pid]['name']} "
                    f"标准 v{std['version']} 考核时段的有效资格，不能安排该场次",
                    examiner_qualifications=qs)
    # 门禁 2：该日已被回溯确认资格无效 -> 不能再安排
    bad_day = conn.execute(
        "SELECT * FROM examiner_invalidations WHERE examiner_id=? AND day_index=?",
        (examiner_id, day_index)).fetchone()
    if bad_day:
        raise error(422, "EXAMINER_DAY_INVALIDATED",
                    f"考官 {examiner['name']} 第 {day_index} 日资格已被确认无效（{bad_day['reason']}），"
                    "该日不能再安排其考核；请更换考官或改期")
    # 门禁 3：同一人不能既是该模块导师又是该场次考官
    mentor_hit = conn.execute(
        "SELECT lr.* FROM learning_records lr WHERE lr.enrollment_id=? AND lr.module_key=? "
        "AND lr.mentor_id=? ORDER BY rowid DESC LIMIT 1",
        (enr["id"], key, examiner_id)).fetchone()
    if mentor_hit:
        add_event(conn, type_="training.exam_conflict_blocked", actor=actor, clock_min=now,
                  message=f"约考被拒：{examiner['name']} 是学员 {emp_map(conn).get(eid, {}).get('name', eid)} "
                          f"模块 {key} 的带教导师（学习记录 {mentor_hit['id']}），不能同时担任该次考核考官",
                  payload={"enrollment_id": enr["id"], "module_key": key,
                           "examiner_id": examiner_id, "learning_id": mentor_hit["id"]})
        raise error(409, "MENTOR_EXAMINER_CONFLICT",
                    f"{examiner['name']} 已是该学员模块 {key} 的带教导师；导师只确认学习完成，"
                    "考核必须由独立考官执行，同一人不能既当导师又当考官",
                    learning_id=mentor_hit["id"])
    # 门禁 4：前置学习必须已经导师确认完成（学习登记 -> 导师确认 -> 才允许约考）
    learn_ok = conn.execute(
        "SELECT 1 FROM learning_records WHERE enrollment_id=? AND module_key=? AND status='confirmed' LIMIT 1",
        (enr["id"], key)).fetchone()
    if learn_ok is None:
        raise error(409, "LEARNING_NOT_CONFIRMED",
                    f"模块 {mod['code']}《{mod['title']}》的学习尚未经指定导师确认完成，不能约考；"
                    "请先登记学习并由导师确认（补学模块同理）")
    # 同模块已有待录入场次
    open_session = conn.execute(
        "SELECT * FROM exam_sessions WHERE enrollment_id=? AND module_key=? AND status='scheduled'",
        (enr["id"], key)).fetchone()
    if open_session:
        raise error(409, "EXAM_SESSION_OPEN",
                    f"模块 {key} 已有待考核场次 {open_session['code']}，请先录入结果或取消后再约",
                    session=session_dict(conn, open_session))
    prior = conn.execute(
        "SELECT COUNT(*) AS c FROM exam_sessions WHERE enrollment_id=? AND module_key=?",
        (enr["id"], key)).fetchone()["c"]
    attempt_no = prior + 1
    round_kind = "first" if prior == 0 else "retake"
    seq_row = conn.execute("SELECT COALESCE(MAX(CAST(SUBSTR(code, 4) AS INTEGER)),0) AS m FROM exam_sessions").fetchone()
    code = f"EX-{int(seq_row['m']) + 1:03d}"
    sid = new_id("ex-")
    exam_minutes = int(body.get("exam_duration_min") or mod["exam_minutes"])
    prep_minutes = int(body.get("prep_minutes") if body.get("prep_minutes") is not None
                       else ENTRY_PREP_MIN)
    conn.execute(
        "INSERT INTO exam_sessions(id,code,enrollment_id,employee_id,post_id,module_key,standard_id,"
        "module_id,attempt_no,round_kind,examiner_id,scheduled_start_min,exam_duration_min,"
        "prep_minutes,status,created_by,created_clock_min) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,"
        "'scheduled',?,?)",
        (sid, code, enr["id"], eid, pid, key, std["id"], mod["id"], attempt_no, round_kind,
         examiner_id, scheduled_start, exam_minutes, prep_minutes, actor.get("id"), now),
    )
    add_event(conn, type_="training.exam_scheduled", actor=actor, clock_min=now,
              message=f"约考 {code}：{emp_map(conn).get(eid, {}).get('name', eid)} 模块 {mod['code']}《{mod['title']}》"
                      f"第 {attempt_no} 次（{('首考' if round_kind == 'first' else '补考')}），"
                      f"考官 {examiner['name']}，{fmt_full(scheduled_start)}，考核 {exam_minutes} 分钟 + 入场准备 {prep_minutes} 分钟",
              payload={"session_id": sid, "code": code, "module_key": key, "attempt_no": attempt_no,
                       "examiner_id": examiner_id, "scheduled_start_min": scheduled_start,
                       "entry_minutes": exam_minutes + prep_minutes})
    return {"session": session_dict(conn, conn.execute(
        "SELECT * FROM exam_sessions WHERE id=?", (sid,)).fetchone())}


def session_dict(conn: sqlite3.Connection, s: sqlite3.Row | dict[str, Any],
                 *, with_observations: bool = True) -> dict[str, Any]:
    d = dict(s)
    maps = emp_map(conn)
    stu = maps.get(d["employee_id"])
    ex = maps.get(d["examiner_id"])
    mod = conn.execute("SELECT code,title FROM training_modules WHERE id=?", (d["module_id"],)).fetchone()
    std = conn.execute("SELECT version FROM training_standards WHERE id=?", (d["standard_id"],)).fetchone()
    obs = []
    if with_observations:
        for o in conn.execute(
            "SELECT o.*, ts.seq AS step_seq, ts.instruction, ts.observation AS step_observation, "
            "ts.criterion, ts.critical FROM exam_observations o JOIN training_steps ts ON ts.id=o.step_id "
            "WHERE o.session_id=? ORDER BY ts.seq, o.rowid", (d["id"],)
        ):
            obs.append({
                "id": o["id"], "step_id": o["step_id"], "seq": o["step_seq"],
                "instruction": o["instruction"], "step_observation": o["step_observation"],
                "criterion": o["criterion"], "critical": bool(o["critical"]),
                "result": o["result"], "note": o["note"],
            })
    return {
        "id": d["id"], "code": d["code"],
        "enrollment_id": d["enrollment_id"],
        "employee_id": d["employee_id"], "employee_name": stu["name"] if stu else d["employee_id"],
        "employee_no": stu["employee_no"] if stu else None,
        "post_id": d["post_id"],
        "post_name": post_map(conn).get(d["post_id"], {}).get("name", d["post_id"]),
        "module_key": d["module_key"],
        "module_code": mod["code"] if mod else d["module_key"],
        "module_title": mod["title"] if mod else d["module_key"],
        "standard_id": d["standard_id"], "standard_version": std["version"] if std else None,
        "attempt_no": d["attempt_no"], "round_kind": d["round_kind"],
        "examiner_id": d["examiner_id"], "examiner_name": ex["name"] if ex else d["examiner_id"],
        "scheduled_start_min": d["scheduled_start_min"],
        "scheduled_text": fmt_full(d["scheduled_start_min"]),
        "day_index": d["scheduled_start_min"] // DAY_MIN,
        "exam_duration_min": d["exam_duration_min"], "prep_minutes": d["prep_minutes"],
        "entry_minutes": int(d["exam_duration_min"]) + int(d["prep_minutes"]),
        "status": d["status"], "verdict": d["verdict"], "return_reason": d["return_reason"],
        "evidence_status": d["evidence_status"], "review_id": d.get("review_id"),
        "created_clock_min": d["created_clock_min"],
        "result_clock_min": d["result_clock_min"],
        "result_text": fmt_full(d["result_clock_min"]) if d["result_clock_min"] else None,
        "observations": obs,
    }


# ---------------------------------------------------------------- 考官录入判定

def record_exam_result(conn: sqlite3.Connection, actor: dict[str, Any], session_id: str,
                        body: dict[str, Any], now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    s = conn.execute("SELECT * FROM exam_sessions WHERE id=?", (session_id,)).fetchone()
    if s is None:
        raise error(404, "SESSION_NOT_FOUND", "考核场次不存在")
    if actor["id"] != s["examiner_id"]:
        raise error(403, "NOT_THE_EXAMINER",
                    f"只有该场次指定考官 {emp_map(conn).get(s['examiner_id'], {}).get('name', s['examiner_id'])} "
                    "可以录入实操判定；导师/负责人/学员不能替考官判分")
    if s["status"] == "completed":
        # 重复签通过：同一考官对同一场次的重复提交幂等返回，不产生第二条证据
        add_event(conn, type_="training.exam_sign_replay", actor=actor, clock_min=now,
                  message=f"场次 {s['code']} 已有判定 {s['verdict']}，重复签通过请求被幂等忽略，证据唯一",
                  payload={"session_id": session_id, "existing_verdict": s["verdict"]})
        return {"session": session_dict(conn, s), "idempotent": True,
                "qualification": _qual_for_session(conn, s)}
    if s["status"] != "scheduled":
        raise error(409, "SESSION_NOT_SCHEDULED", f"场次状态为 {s['status']}，不能录入判定")
    steps = conn.execute(
        "SELECT * FROM training_steps WHERE module_id=? ORDER BY seq,rowid", (s["module_id"],)).fetchall()
    obs_in = body.get("observations") or []
    by_step = {o.get("step_id"): o for o in obs_in}
    missing = [st["seq"] for st in steps if st["id"] not in by_step]
    if missing:
        raise error(422, "OBSERVATIONS_INCOMPLETE",
                    f"必须对模块全部 {len(steps)} 个文本步骤逐条记录观察，缺少步骤序号：{missing}",
                    missing_step_seqs=missing)
    normalized = []
    for st in steps:
        o = by_step[st["id"]]
        result = o.get("result")
        if result not in ("ok", "issue"):
            raise error(422, "BAD_OBSERVATION", f"步骤 {st['seq']} 的观察结果必须是 ok 或 issue")
        normalized.append((st["id"], result, str(o.get("note", "") or "")))
    issue_steps = [x for x in normalized if x[1] == "issue"]
    verdict = body.get("verdict")
    reason = str(body.get("return_reason", "") or "")
    if verdict not in ("pass", "return"):
        raise error(422, "BAD_VERDICT", "判定必须是 pass（通过）或 return（退回）")
    if verdict == "pass" and issue_steps:
        raise error(422, "PASS_HAS_ISSUES",
                    f"存在 {len(issue_steps)} 个观察项记录为不达标（issue），与「通过」矛盾；"
                    "请据实改判退回并写明缺口，不能凭总评覆盖逐步骤观察")
    if verdict == "return" and not issue_steps and not reason.strip():
        raise error(422, "RETURN_WITHOUT_FINDING",
                    "退回必须至少有一个观察项 issue 或填写退回原因（说明缺什么、补什么）")

    conn.execute(
        "UPDATE exam_sessions SET status='completed', verdict=?, result_clock_min=?, "
        "return_reason=?, evidence_status='valid' WHERE id=?",
        (verdict, now, reason, session_id),
    )
    for step_id, result, note in normalized:
        conn.execute(
            "INSERT INTO exam_observations(id,session_id,step_id,result,note) VALUES(?,?,?,?,?)",
            (new_id("ob-"), session_id, step_id, result, note),
        )
    sd = session_dict(conn, conn.execute("SELECT * FROM exam_sessions WHERE id=?", (session_id,)).fetchone())
    if verdict == "pass":
        add_event(conn, type_="training.exam_passed", actor=actor, clock_min=now,
                  message=f"考官 {actor['name']} 逐步骤观察后判 {sd['employee_name']} 模块 {sd['module_code']} "
                          f"第 {sd['attempt_no']} 次考核通过（{sd['code']}，{len(steps)} 步全部合格）",
                  payload={"session_id": session_id, "code": sd["code"], "module_key": s["module_key"],
                           "attempt_no": s["attempt_no"], "standard_version": sd["standard_version"]})
    else:
        issue_desc = "；".join(
            f"步骤{next(st['seq'] for st in steps if st['id']==sid)}"
            for sid, res, _ in normalized if res == "issue") or reason
        add_event(conn, type_="training.exam_returned", actor=actor, clock_min=now,
                  message=f"考官 {actor['name']} 判 {sd['employee_name']} 模块 {sd['module_code']} 第 {sd['attempt_no']} "
                          f"次考核退回（{sd['code']}）：{issue_desc}；仅该模块需补学补考，既有通过记录保留",
                  payload={"session_id": session_id, "code": sd["code"], "module_key": s["module_key"],
                           "issue_steps": [x[0] for x in issue_steps], "reason": reason})
    qualification = None
    readiness = None
    if verdict == "pass":
        qualification = evaluate_and_activate(conn, s["employee_id"], s["post_id"], s["standard_id"], now)
        readiness = current_readiness(conn, s["employee_id"], s["post_id"])
    return {"session": sd, "qualification": qualification, "readiness": readiness, "idempotent": False}


def _qual_for_session(conn: sqlite3.Connection, s: sqlite3.Row) -> dict[str, Any] | None:
    q = conn.execute(
        "SELECT * FROM qualifications WHERE employee_id=? AND post_id=? AND standard_id=?",
        (s["employee_id"], s["post_id"], s["standard_id"])).fetchone()
    return qualification_dict(conn, q) if q else None


# ---------------------------------------------------------------- 标准升级与覆盖判定

def publish_standard_version(
    conn: sqlite3.Connection, actor: dict[str, Any], body: dict[str, Any], now: int | None = None
) -> dict[str, Any]:
    """发布一个新版本标准（含模块与步骤）；同岗位旧 active 版本置为 superseded。"""
    now = now if now is not None else now_min(conn)
    pid = body["post_id"]
    if not conn.execute("SELECT 1 FROM posts WHERE id=?", (pid,)).fetchone():
        raise error(404, "POST_NOT_FOUND", "岗位不存在")
    last = conn.execute("SELECT COALESCE(MAX(version),0) AS v FROM training_standards WHERE post_id=?",
                        (pid,)).fetchone()["v"]
    version = int(body.get("version") or last + 1)
    sid = body.get("id") or f"std-{pid.replace('post-', '')}-v{version}"
    if conn.execute("SELECT 1 FROM training_standards WHERE id=?", (sid,)).fetchone():
        raise error(409, "STANDARD_EXISTS", f"标准 {sid} 已存在")
    conn.execute("UPDATE training_standards SET status='superseded' WHERE post_id=? AND status='active'", (pid,))
    conn.execute(
        "INSERT INTO training_standards(id,post_id,code,version,status,title,change_note,"
        "published_by,created_clock_min,published_clock_min) VALUES(?,?,?,?,'active',?,?,?,?,?)",
        (sid, pid, body.get("code") or f"STD-{pid.replace('post-', '').upper()}", version,
         body["title"], body.get("change_note", ""), actor.get("id"), now, now),
    )
    for mi, m in enumerate(body.get("modules", []), start=1):
        mid = m.get("id") or f"tm-{sid}-{m['module_key'].lower()}"
        conn.execute(
            "INSERT INTO training_modules(id,standard_id,module_key,seq,code,title,learn_minutes,"
            "exam_minutes,is_new_in_version) VALUES(?,?,?,?,?,?,?,?,?)",
            (mid, sid, m["module_key"], int(m.get("seq", mi)), m.get("code") or m["module_key"],
             m["title"], int(m.get("learn_minutes", 10)), int(m.get("exam_minutes", 5)),
             1 if m.get("is_new") else 0),
        )
        for si, st in enumerate(m.get("steps", []), start=1):
            conn.execute(
                "INSERT INTO training_steps(id,module_id,seq,instruction,observation,criterion,critical) "
                "VALUES(?,?,?,?,?,?,?)",
                (st.get("id") or new_id("ts-"), mid, int(st.get("seq", si)), st["instruction"],
                 st["observation"], st["criterion"], 1 if st.get("critical") else 0),
            )
    add_event(conn, type_="training.standard_published", actor=actor, clock_min=now,
              message=f"{actor['name']} 发布 {post_map(conn).get(pid, {}).get('name', pid)} 培训标准 v{version}"
                      f"（{body.get('change_note', body['title'])}）；旧版本转为历史适用标准",
              payload={"standard_id": sid, "version": version,
                       "module_keys": [m["module_key"] for m in body.get("modules", [])]})
    return {"standard": standard_dict(conn, conn.execute(
        "SELECT * FROM training_standards WHERE id=?", (sid,)).fetchone())}


# 题目样例的虚构设备：星桥 XQ-DEV-07 多功能蒸烤一体机（纯文本步骤，无真实设备）
SAFETY_MODULE = {
    "module_key": "KM-04", "code": "KM-04", "title": "新增安全确认：急停与燃气双确认",
    "learn_minutes": 10, "exam_minutes": 5, "is_new": True,
    "steps": [
        {"seq": 1, "instruction": "开班前核对 XQ-DEV-07 设备编号与当班任务单，确认急停按钮无遮挡、标识清晰。",
         "observation": "学员手指急停按钮并口述其位置与用途，按钮周围无物料堆放。",
         "criterion": "能在 10 秒内指出急停位置并说明按下后设备应立即断电；遮挡即不通过。", "critical": True},
        {"seq": 2, "instruction": "按规程关闭燃气总阀并观察压力表归零，再执行一次急停断电测试。",
         "observation": "学员依次操作燃气阀与急停，目视压力表回到 0、设备指示灯熄灭。",
         "criterion": "两个安全动作顺序正确且都有可观察结果；跳过任一动作即不通过。", "critical": True},
        {"seq": 3, "instruction": "与搭档执行双人复述确认：一人报「急停已按、燃气已关」，另一人复核并在观察记录签字。",
         "observation": "学员完成口头复述并等待复核人确认，记录中留下双方签字位。",
         "criterion": "复述内容与实际状态一致且取得第二人确认；未双人确认即不通过。", "critical": False},
    ],
}

V1_MODULES = [
    {
        "module_key": "KM-01", "code": "KM-01", "title": "设备开机与点检",
        "learn_minutes": 10, "exam_minutes": 5,
        "steps": [
            {"seq": 1, "instruction": "核对 XQ-DEV-07 蒸烤一体机设备编号、电源与给水接口，检查电源线无破损。",
             "observation": "学员逐项指认编号/电源/给水并口述检查结果。",
             "criterion": "三项核对全部完成且口述与现场一致，缺项即不通过。", "critical": False},
            {"seq": 2, "instruction": "合通电闸、按开机键，等待自检程序完成并确认无故障代码。",
             "observation": "学员操作开机并读出自检结果（无 E 类故障码）。",
             "criterion": "开机流程正确、自检通过；出现故障码未处置即不通过。", "critical": True},
            {"seq": 3, "instruction": "填写开班点检表并签名，记录点检时间。",
             "observation": "点检表字段完整、签名与时间齐全。",
             "criterion": "记录完整可追溯；漏签或时间缺失即不通过。", "critical": False},
        ],
    },
    {
        "module_key": "KM-02", "code": "KM-02", "title": "投料与温控操作",
        "learn_minutes": 10, "exam_minutes": 5,
        "steps": [
            {"seq": 1, "instruction": "按任务单称量食材并装入蒸屉，确认装载量不超过刻度线。",
             "observation": "学员称量、装屉并对照刻度线说明装载量。",
             "criterion": "称量误差在 ±5% 内且不超刻度；超载即不通过。", "critical": False},
            {"seq": 2, "instruction": "设置目标温度 180℃ 与时间 12 分钟，启动后每 2 分钟观察一次温控读数。",
             "observation": "学员设定参数并在观察时点读出实际温度。",
             "criterion": "设定值正确；实际温度偏差超过 ±2℃ 时必须复校，未复校即不通过。", "critical": True},
            {"seq": 3, "instruction": "到时佩戴防烫手套取出蒸屉，确认成品状态并记录温区数据。",
             "observation": "学员佩戴手套取物、记录温度与时间。",
             "criterion": "防护到位、记录真实；徒手取高温蒸屉或漏记录即不通过。", "critical": False},
        ],
    },
    {
        "module_key": "KM-03", "code": "KM-03", "title": "停机清洁与安全收尾",
        "learn_minutes": 10, "exam_minutes": 5,
        "steps": [
            {"seq": 1, "instruction": "任务结束后关机、断开电闸，待腔体降温至 60℃ 以下再开始清洁。",
             "observation": "学员执行关机断电并测量/等待腔体温度。",
             "criterion": "断电顺序正确且确认降温；高温清洁即不通过。", "critical": True},
            {"seq": 2, "instruction": "拆卸蒸屉与接水盘，用中性清洁剂清理腔体与密封条，清水擦净。",
             "observation": "学员按拆卸-清洁-复位顺序操作，密封条无残留。",
             "criterion": "清洁无死角、部件复位；遗漏密封条清洁即不通过。", "critical": False},
            {"seq": 3, "instruction": "填写收尾记录、关闭燃气总阀并交接给下一班。",
             "observation": "收尾记录完整，燃气阀关闭并完成口头交接。",
             "criterion": "记录/关阀/交接三项齐全；漏关燃气阀即不通过。", "critical": True},
        ],
    },
]


def upgrade_safety_standard(conn: sqlite3.Connection, actor: dict[str, Any], post_id: str = "post-kitchen",
                            now: int | None = None) -> dict[str, Any]:
    """演练：在 v1 三模块基础上发布 v2，新增 KM-04 安全确认（不自动声明覆盖）。"""
    now = now if now is not None else now_min(conn)
    v1 = active_standard(conn, post_id)
    if v1 is None:
        raise error(409, "NO_V1", "尚无 v1 标准可升级")
    if conn.execute(
        "SELECT 1 FROM training_standards WHERE post_id=? AND version>=2", (post_id,)
    ).fetchone():
        raise error(409, "STANDARD_V2_EXISTS", "v2 标准已发布；覆盖判定请走 coverage 接口")
    modules = []
    for m in V1_MODULES:  # 内容与 v1 一致（键/步骤/判定条件不变）
        modules.append({**m, "id": f"tm-std-{post_id.replace('post-', '')}-v2-{m['module_key'].lower()}"})
    modules.append({**SAFETY_MODULE,
                    "id": f"tm-std-{post_id.replace('post-', '')}-v2-km04"})
    body = {
        "post_id": post_id, "id": f"std-{post_id.replace('post-', '')}-v2", "version": 2,
        "code": "KITCHEN-STD",
        "title": "后厨岗位实操标准 v2（新增急停与燃气双确认）",
        "change_note": "新增安全确认模块 KM-04；KM-01~KM-03 文本步骤与判定条件维持不变。"
                       "既有证据能否覆盖须由培训负责人逐条声明，不得靠改标题自动齐全。",
        "modules": modules,
    }
    return publish_standard_version(conn, actor, body, now=now)


def declare_coverage(conn: sqlite3.Connection, actor: dict[str, Any], standard_id: str,
                      items: list[dict[str, Any]], now: int | None = None) -> dict[str, Any]:
    """培训负责人对新版本各模块逐条作出覆盖判定（含理由）。"""
    now = now if now is not None else now_min(conn)
    std = conn.execute("SELECT * FROM training_standards WHERE id=?", (standard_id,)).fetchone()
    if std is None:
        raise error(404, "STANDARD_NOT_FOUND", "标准不存在")
    saved = []
    for it in items:
        key = it["module_key"]
        mod = module_by_key(conn, standard_id, key)
        if mod is None:
            raise error(404, "MODULE_NOT_FOUND", f"标准 {standard_id} 不含模块 {key}")
        covered = 1 if it.get("covered") else 0
        src_std = it.get("source_standard_id") or std["id"]
        src_key = it.get("source_module_key") or key
        if covered and not conn.execute(
            "SELECT 1 FROM training_standards WHERE id=?", (src_std,)).fetchone():
            raise error(422, "SOURCE_STANDARD_NOT_FOUND", f"来源标准 {src_std} 不存在")
        conn.execute(
            "INSERT INTO standard_coverage(id,new_standard_id,module_key,source_standard_id,"
            "source_module_key,covered,rationale,decided_by,decided_clock_min) "
            "VALUES(?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(new_standard_id,module_key) DO UPDATE SET source_standard_id=excluded.source_standard_id,"
            "source_module_key=excluded.source_module_key,covered=excluded.covered,"
            "rationale=excluded.rationale,decided_by=excluded.decided_by,"
            "decided_clock_min=excluded.decided_clock_min",
            (new_id("cov-"), standard_id, key, src_std, src_key, covered,
             str(it.get("rationale", "")), actor.get("id"), now),
        )
        saved.append(key)
    add_event(conn, type_="training.coverage_declared", actor=actor, clock_min=now,
              message=f"{actor['name']} 对标准 v{std['version']} 的 {len(saved)} 个模块作出既有证据覆盖判定："
                      f"{', '.join(saved)}",
              payload={"standard_id": standard_id, "items": items})
    return {"standard": standard_dict(conn, conn.execute(
        "SELECT * FROM training_standards WHERE id=?", (standard_id,)).fetchone())}


# ---------------------------------------------------------------- 考官资格无效与证据复核

def invalidate_examiner_day(conn: sqlite3.Connection, actor: dict[str, Any], body: dict[str, Any],
                            now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    examiner_id = body["examiner_id"]
    day_index = int(body["day_index"])
    reason = str(body.get("reason", "") or "考官当日资格经复查确认无效")
    examiner = conn.execute("SELECT * FROM employees WHERE id=?", (examiner_id,)).fetchone()
    if examiner is None:
        raise error(404, "EXAMINER_NOT_FOUND", "考官不存在")
    pid = body.get("post_id") or "post-kitchen"
    if conn.execute("SELECT 1 FROM examiner_invalidations WHERE examiner_id=? AND day_index=?",
                    (examiner_id, day_index)).fetchone():
        raise error(409, "INVALIDATION_EXISTS", "该考官该日的无效确认已登记")
    inv_id = new_id("inv-")
    conn.execute(
        "INSERT INTO examiner_invalidations(id,examiner_id,post_id,day_index,reason,recorded_by,"
        "recorded_clock_min) VALUES(?,?,?,?,?,?,?)",
        (inv_id, examiner_id, pid, day_index, reason, actor.get("id"), now),
    )
    # 定位该考官当日已签署的全部考核场次（以判定时刻为准，未判定的按计划时刻）
    day_start = day_index * DAY_MIN
    day_end = day_start + DAY_MIN
    sessions = conn.execute(
        "SELECT * FROM exam_sessions WHERE examiner_id=? AND COALESCE(result_clock_min, scheduled_start_min) "
        ">= ? AND COALESCE(result_clock_min, scheduled_start_min) < ? "
        "AND status='completed' ORDER BY result_clock_min,rowid",
        (examiner_id, day_start, day_end),
    ).fetchall()
    code_row = conn.execute("SELECT COALESCE(MAX(CAST(SUBSTR(code,4) AS INTEGER)),0) AS m FROM evidence_reviews").fetchone()
    review_code = f"RV-{int(code_row['m']) + 1:03d}"
    review_id = new_id("rv-")
    conn.execute(
        "INSERT INTO evidence_reviews(id,code,reason,triggered_by,triggered_clock_min,status) "
        "VALUES(?,?,?,?,?, 'open')",
        (review_id, review_code, f"考官 {examiner['name']} 第{day_index}日资格无效：{reason}",
         actor.get("id"), now),
    )
    items = []
    affected_qual_ids: set[str] = set()
    for s in sessions:
        prior = s["evidence_status"]
        conn.execute(
            "INSERT INTO evidence_review_items(id,review_id,session_id,examiner_id,day_index,prior_evidence_status) "
            "VALUES(?,?,?,?,?,?)",
            (new_id("rvi-"), review_id, s["id"], examiner_id, day_index, prior),
        )
        if prior == "valid":
            conn.execute(
                "UPDATE exam_sessions SET evidence_status='under_review', review_id=? WHERE id=?",
                (review_id, s["id"]),
            )
        items.append({"session": session_dict(conn, s), "prior_evidence_status": prior})
        for q in conn.execute("SELECT * FROM qualifications WHERE employee_id=? AND post_id=?",
                              (s["employee_id"], s["post_id"])).fetchall():
            ev = json.loads(q["evidence_json"] or "{}")
            if any(isinstance(v, dict) and v.get("session_id") == s["id"] for v in ev.values()):
                affected_qual_ids.add(q["id"])
    for qid in affected_qual_ids:
        conn.execute(
            "UPDATE qualifications SET status='evidence_review', review_id=? WHERE id=? AND status='active'",
            (review_id, qid),
        )
    add_event(conn, type_="training.examiner_invalidated", actor=actor, clock_min=now,
              message=f"{actor['name']} 确认考官 {examiner['name']} 第{day_index}日资格无效；"
                      f"已定位其当日签署的 {len(sessions)} 场考核并全部转入复核 {review_code}；"
                      f"涉及资格 {len(affected_qual_ids)} 个暂停用于新激活；学习事实保留，未停用考官账号",
              payload={"invalidation_id": inv_id, "review_id": review_id, "review_code": review_code,
                       "located_session_ids": [s["id"] for s in sessions],
                       "affected_qualification_ids": sorted(affected_qual_ids)})
    return {"review": review_dict(conn, conn.execute(
        "SELECT * FROM evidence_reviews WHERE id=?", (review_id,)).fetchone()),
        "located_sessions": [session_dict(conn, s) for s in sessions],
        "affected_qualification_ids": sorted(affected_qual_ids)}


def review_dict(conn: sqlite3.Connection, r: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
    d = dict(r)
    items = []
    for it in conn.execute(
        "SELECT eri.*, es.code AS session_code, es.verdict, es.module_key, es.employee_id, "
        "es.examiner_id, es.result_clock_min FROM evidence_review_items eri "
        "JOIN exam_sessions es ON es.id=eri.session_id WHERE eri.review_id=? ORDER BY eri.rowid", (d["id"],)
    ):
        stu = emp_map(conn).get(it["employee_id"], {})
        items.append({
            "id": it["id"], "session_id": it["session_id"], "session_code": it["session_code"],
            "module_key": it["module_key"], "verdict": it["verdict"],
            "employee_id": it["employee_id"], "employee_name": stu.get("name", it["employee_id"]),
            "examiner_id": it["examiner_id"], "day_index": it["day_index"],
            "prior_evidence_status": it["prior_evidence_status"],
            "result_text": fmt_full(it["result_clock_min"]) if it["result_clock_min"] else None,
        })
    trig = emp_map(conn).get(d.get("triggered_by") or "", {})
    res = emp_map(conn).get(d.get("resolved_by") or "", {})
    return {
        "id": d["id"], "code": d["code"], "reason": d["reason"], "status": d["status"],
        "triggered_by_name": trig.get("name"), "triggered_clock_min": d["triggered_clock_min"],
        "triggered_text": fmt_full(d["triggered_clock_min"]),
        "resolution": d.get("resolution", ""), "resolved_by_name": res.get("name"),
        "resolved_clock_min": d.get("resolved_clock_min"),
        "resolved_text": fmt_full(d["resolved_clock_min"]) if d.get("resolved_clock_min") else None,
        "items": items,
    }


def resolve_review(conn: sqlite3.Connection, actor: dict[str, Any], review_id: str,
                   decision: str, resolution: str, now: int | None = None) -> dict[str, Any]:
    now = now if now is not None else now_min(conn)
    r = conn.execute("SELECT * FROM evidence_reviews WHERE id=?", (review_id,)).fetchone()
    if r is None:
        raise error(404, "REVIEW_NOT_FOUND", "复核单不存在")
    if r["status"] != "open":
        raise error(409, "REVIEW_CLOSED", f"复核单 {r['code']} 已结案（{r['status']}）")
    if decision not in ("uphold", "overturn"):
        raise error(422, "BAD_DECISION", "decision 必须是 uphold（证据维持有效）或 overturn（证据不予维持）")
    items = conn.execute("SELECT * FROM evidence_review_items WHERE review_id=?", (review_id,)).fetchall()
    if decision == "uphold":
        for it in items:
            conn.execute("UPDATE exam_sessions SET evidence_status='valid', review_id=NULL WHERE id=?",
                         (it["session_id"],))
        status = "upheld"
        action_msg = "复核维持：观察记录与步骤证据完整，相关通过证据恢复有效"
    else:
        for it in items:
            conn.execute("UPDATE exam_sessions SET evidence_status='voided' WHERE id=?",
                         (it["session_id"],))
        status = "overturned"
        action_msg = "复核不通过：考官当日资格无效，其签署的通过证据作废，相关模块须重新考核"
    conn.execute(
        "UPDATE evidence_reviews SET status=?, resolution=?, resolved_by=?, resolved_clock_min=? WHERE id=?",
        (status, resolution or action_msg, actor.get("id"), now, review_id),
    )
    # 重算受影响资格
    affected = conn.execute(
        "SELECT DISTINCT q.* FROM qualifications q JOIN evidence_review_items eri "
        "ON eri.session_id IN (SELECT json_each.value FROM qualifications, json_each(qualifications.evidence_json) "
        "WHERE qualifications.id=q.id) WHERE eri.review_id=?", (review_id,)).fetchall()
    # 上面的 JSON 关联在 SQLite 中可用但写法复杂；改用 Python 侧扫描更稳
    for qrow in conn.execute("SELECT * FROM qualifications WHERE review_id=? OR status='evidence_review'",
                              (review_id,)).fetchall():
        ev = json.loads(qrow["evidence_json"] or "{}")
        refs = {v.get("session_id") for v in ev.values() if isinstance(v, dict)}
        item_sids = {it["session_id"] for it in items}
        if not (refs & item_sids):
            continue
        if decision == "uphold":
            readiness = readiness_for_standard(conn, qrow["employee_id"], qrow["post_id"],
                                                conn.execute("SELECT * FROM training_standards WHERE id=?",
                                                             (qrow["standard_id"],)).fetchone())
            if readiness["ready"]:
                conn.execute("UPDATE qualifications SET status='active', review_id=NULL WHERE id=?", (qrow["id"],))
        else:
            conn.execute("UPDATE qualifications SET status='suspended', review_id=? WHERE id=?",
                         (review_id, qrow["id"]))
    add_event(conn, type_="training.review_resolved", actor=actor, clock_min=now,
              message=f"{actor['name']} 结案复核 {r['code']}：{action_msg}；{resolution or ''}",
              payload={"review_id": review_id, "decision": decision})
    return {"review": review_dict(conn, conn.execute(
        "SELECT * FROM evidence_reviews WHERE id=?", (review_id,)).fetchone())}


# ---------------------------------------------------------------- 工时统计 / 受影响班 / 总览

def workload_stats(conn: sqlite3.Connection) -> dict[str, Any]:
    sessions = conn.execute(
        "SELECT * FROM exam_sessions WHERE status<>'cancelled' ORDER BY scheduled_start_min,rowid"
    ).fetchall()
    entries = [_session_brief(conn, s) for s in sessions]
    by_examiner: dict[str, dict[str, Any]] = {}
    by_day: dict[int, dict[str, Any]] = {}
    for e in entries:
        ex = by_examiner.setdefault(e["examiner_id"], {
            "examiner_id": e["examiner_id"], "examiner_name": e["examiner_name"],
            "entries": 0, "exam_minutes": 0, "prep_minutes": 0, "total_minutes": 0,
            "pass": 0, "return": 0,
        })
        ex["entries"] += 1
        ex["exam_minutes"] += e["exam_duration_min"]
        ex["prep_minutes"] += e["prep_minutes"]
        ex["total_minutes"] += e["entry_minutes"]
        if e["verdict"] == "pass":
            ex["pass"] += 1
        elif e["verdict"] == "return":
            ex["return"] += 1
        d = by_day.setdefault(e["day_index"], {"day_index": e["day_index"], "entries": 0, "total_minutes": 0})
        d["entries"] += 1
        d["total_minutes"] += e["entry_minutes"]
    # 组织路线对比：以 v1 样例标准（三模块各考 5 分钟）+ 每次入场准备 5 分钟计算
    v1 = conn.execute(
        "SELECT * FROM training_standards WHERE post_id='post-kitchen' AND version=1"
    ).fetchone()
    compare = None
    if v1 is not None:
        mods = conn.execute("SELECT * FROM training_modules WHERE standard_id=? ORDER BY seq", (v1["id"],)).fetchall()
        exam_total = sum(int(m["exam_minutes"]) for m in mods)
        n = len(mods)
        prep = ENTRY_PREP_MIN
        module_route = {"mode": "module_by_module", "entries": n,
                        "exam_minutes": exam_total, "prep_minutes": n * prep,
                        "total_minutes": exam_total + n * prep,
                        "first_result": "第1个模块学完当日即出首项结果（样例：第1日）",
                        "tradeoff": "多次入场与交接，但通过证据逐项积累、学员早知道补哪里、可拼零散考官时段"}
        unified_route = {"mode": "one_shot", "entries": 1,
                         "exam_minutes": exam_total, "prep_minutes": prep,
                         "total_minutes": exam_total + prep,
                         "first_result": "全部学完后第3日一次考核才出首次结果",
                         "tradeoff": "少零散预约、考官可看连续过程，但早学模块要等到最后才知道是否会做"}
        compare = {"module_count": n, "exam_each_minutes": int(mods[0]["exam_minutes"]) if mods else 5,
                   "entry_prep_minutes": prep,
                   "module_route": module_route, "unified_route": unified_route,
                   "note": "少一次入场只减少一次准备工时，不减少任何必考模块；两条路线都要求全部模块有效通过。"
                           "本系统采用分模块随学随考，统一路线仅作工时与反馈时机对照，不建第二套考核。"}
    sample_first_attempts = [e for e in entries if e["module_key"] in ("KM-01", "KM-02", "KM-03")
                             and e["round_kind"] == "first" and e["employee_id"] == "emp-miao"]
    return {
        "entries": entries,
        "total_entries": len(entries),
        "total_examiner_minutes": sum(e["entry_minutes"] for e in entries),
        "total_exam_minutes": sum(e["exam_duration_min"] for e in entries),
        "total_prep_minutes": sum(e["prep_minutes"] for e in entries),
        "by_examiner": sorted(by_examiner.values(), key=lambda x: -x["total_minutes"]),
        "by_day": sorted(by_day.values(), key=lambda x: x["day_index"]),
        "organization_compare": compare,
        "miao_sample_first_entries": [{"code": e["code"], "module_key": e["module_key"],
                                        "day_index": e["day_index"], "entry_minutes": e["entry_minutes"],
                                        "verdict": e["verdict"]} for e in sample_first_attempts],
    }


def affected_shifts(conn: sqlite3.Connection, now: int | None = None) -> list[dict[str, Any]]:
    """已发布班次中，承担人在培训体系内但当前适用标准资格未就绪的未来/在途班次。"""
    now = now if now is not None else now_min(conn)
    gate = qual_gate_map(conn)
    maps = {"employees": emp_map(conn), "posts": post_map(conn),
            "stores": {r["id"]: dict(r) for r in conn.execute("SELECT * FROM stores")}}
    out = []
    rows = conn.execute(
        "SELECT * FROM shifts WHERE status='published' ORDER BY start_min"
    ).fetchall()
    for sh in rows:
        g = gate.get((sh["assignee_id"], sh["post_id"]))
        if not g or g.get("ready"):
            continue
        d = dict(sh)
        emp = maps["employees"].get(d["assignee_id"], {})
        post = maps["posts"].get(d["post_id"], {})
        store = maps["stores"].get(d["store_id"], {})
        # 可替换人选：当前标准就绪，或持有覆盖该时段的有效岗位技能（老员工证据）
        candidates = []
        for e in conn.execute("SELECT * FROM employees WHERE active=1 AND role IN ('employee','lead')").fetchall():
            eid = e["id"]
            if eid == d["assignee_id"]:
                continue
            eg = gate.get((eid, d["post_id"]))
            qual_ready = bool(eg and eg.get("ready"))
            skill_ok = conn.execute(
                "SELECT 1 FROM skills WHERE employee_id=? AND post_id=? AND valid_from_min<=? "
                "AND (valid_to_min IS NULL OR valid_to_min>=?) LIMIT 1",
                (eid, d["post_id"], d["start_min"], d["end_min"]),
            ).fetchone() is not None
            if qual_ready or skill_ok:
                candidates.append({"id": eid, "name": e["name"], "employee_no": e["employee_no"],
                                   "basis": "training_qualification" if qual_ready else "legacy_skill"})
        out.append({
            "shift_id": d["id"], "code": d["code"],
            "store_name": store.get("name", d["store_id"]),
            "post_id": d["post_id"], "post_name": post.get("name", d["post_id"]),
            "assignee_id": d["assignee_id"], "assignee_name": emp.get("name", d["assignee_id"]),
            "assignee_no": emp.get("employee_no"),
            "start_min": d["start_min"], "end_min": d["end_min"],
            "range_text": fmt_full(d["start_min"]) + " → " + fmt(d["end_min"]).split(" ")[-1],
            "is_future": d["start_min"] >= now,
            "is_ongoing": d["start_min"] <= now < d["end_min"],
            "gate": {k: g.get(k) for k in ("standard_id", "message", "missing_keys",
                                           "failed_keys", "review_keys", "basis")},
            "replacement_candidates": candidates,
        })
    return out


def overview(conn: sqlite3.Connection) -> dict[str, Any]:
    now = now_min(conn)
    maps = {"employees": emp_map(conn), "posts": post_map(conn)}
    standards = [standard_dict(conn, r, maps) for r in conn.execute(
        "SELECT * FROM training_standards ORDER BY post_id, version")]
    enrollments = [enrollment_dict(conn, r) for r in conn.execute(
        "SELECT * FROM training_enrollments ORDER BY enrolled_clock_min,rowid")]
    sessions = [session_dict(conn, r) for r in conn.execute(
        "SELECT * FROM exam_sessions ORDER BY created_clock_min,rowid")]
    reviews = [review_dict(conn, r) for r in conn.execute(
        "SELECT * FROM evidence_reviews ORDER BY triggered_clock_min,rowid")]
    quals = [qualification_dict(conn, r) for r in conn.execute(
        "SELECT * FROM qualifications ORDER BY activated_clock_min,rowid")]
    examiner_quals = [examiner_qual_dict(conn, r) for r in conn.execute(
        "SELECT * FROM examiner_qualifications ORDER BY created_clock_min,rowid")]
    invalidations = [dict(r) for r in conn.execute(
        "SELECT * FROM examiner_invalidations ORDER BY recorded_clock_min,rowid")]
    affected = affected_shifts(conn, now)
    workload = workload_stats(conn)
    open_reviews = [r for r in reviews if r["status"] == "open"]
    active_quals = [q for q in quals if q["status"] == "active"]
    return {
        "clock": {"now_min": now, "now_text": fmt(now), "now_full": fmt_full(now)},
        "standards": standards,
        "enrollments": enrollments,
        "sessions": sessions,
        "reviews": reviews,
        "open_reviews": open_reviews,
        "qualifications": quals,
        "active_qualifications": active_quals,
        "examiner_qualifications": examiner_quals,
        "examiner_invalidations": invalidations,
        "affected_shifts": affected,
        "workload": workload,
        "employees": [emp_brief(e) for e in maps["employees"].values()],
        "posts": [dict(r) for r in conn.execute("SELECT * FROM posts ORDER BY code")],
        "counts": {
            "standards": len(standards),
            "enrollments": len(enrollments),
            "sessions": len(sessions),
            "qualifications_active": len(active_quals),
            "reviews_open": len(open_reviews),
            "affected_shifts": len(affected),
            "examiner_minutes": workload["total_examiner_minutes"],
        },
    }


# ---------------------------------------------------------------- 一键培训演示剧本

def run_training_showcase(conn: sqlite3.Connection) -> dict[str, Any]:
    """重置为种子基线后，按题目剧本完整编排培训弧线（经同一套服务函数）。"""
    from . import services  # 延迟导入避免与 services -> training_service 的环

    services.reseed(conn)  # 重建全部表 + seed_all（含培训基线目录）
    gu = dict(conn.execute("SELECT * FROM employees WHERE id='emp-gu'").fetchone())
    zhou = dict(conn.execute("SELECT * FROM employees WHERE id='emp-zhou'").fetchone())
    chen = dict(conn.execute("SELECT * FROM employees WHERE id='emp-chen'").fetchone())
    zheng = dict(conn.execute("SELECT * FROM employees WHERE id='emp-zheng'").fetchone())
    yan = dict(conn.execute("SELECT * FROM employees WHERE id='emp-yan'").fetchone())
    miao = dict(conn.execute("SELECT * FROM employees WHERE id='emp-miao'").fetchone())
    tong = dict(conn.execute("SELECT * FROM employees WHERE id='emp-tong'").fetchone())
    b = dict(conn.execute("SELECT * FROM employees WHERE id='emp-b'").fetchone())
    g = dict(conn.execute("SELECT * FROM employees WHERE id='emp-g'").fetchone())
    en_miao = conn.execute("SELECT id FROM training_enrollments WHERE employee_id='emp-miao'").fetchone()["id"]
    en_tong = conn.execute("SELECT id FROM training_enrollments WHERE employee_id='emp-tong'").fetchone()["id"]

    def D(day: int, h: int, m: int = 0) -> int:
        return day * DAY_MIN + h * 60 + m

    def steps_of(key: str, standard_id: str | None = None):
        if standard_id is None:
            std = active_standard(conn, "post-kitchen")
            standard_id = std["id"]
        mod = module_by_key(conn, standard_id, key)
        return conn.execute("SELECT id FROM training_steps WHERE module_id=? ORDER BY seq", (mod["id"],)).fetchall()

    def all_ok(key: str, standard_id: str | None = None):
        return [{"step_id": r["id"], "result": "ok", "note": "操作与观察一致"} for r in steps_of(key, standard_id)]

    report: dict[str, Any] = {"steps": []}

    def log(name: str, **kw):
        report["steps"].append({"step": name, **kw})

    # ---------- 背景：童同的混合标准证据（v1 的 KM-01/02，稍后 v2 的 KM-03） ----------
    set_now(conn, D(0, 8, 50))
    for key, day, examiner, res_t in (("KM-01", 0, zheng, D(0, 11, 5)), ("KM-02", 1, yan, D(1, 11, 5))):
        set_now(conn, D(day, 10, 50))
        lr = register_learning(conn, tong, {
            "enrollment_id": en_tong, "module_key": key, "kind": "initial",
            "mentor_id": "emp-chen", "duration_minutes": 10, "completed_clock_min": D(day, 10, 50)},
            now=D(day, 10, 50))
        confirm_learning(conn, chen, lr["learning"]["id"], now=D(day, 10, 51))
        set_now(conn, D(day, 11, 0))
        sch = schedule_exam(conn, gu, {
            "enrollment_id": en_tong, "module_key": key, "examiner_id": examiner["id"],
            "scheduled_start_min": D(day, 11, 0)}, now=D(day, 11, 0))["session"]
        set_now(conn, res_t)
        rec = record_exam_result(conn, examiner, sch["id"],
                                 {"verdict": "pass", "observations": all_ok(key)}, now=res_t)
        log(f"tong-{key}-v1-pass", code=sch["code"], verdict="pass", at=res_t)

    # ---------- 样例主线：苗芽三模块，各学 10 分钟，第 1/2/3 日学完 ----------
    # 第1日 KM-01：学习 09:00-09:10，导师陈岸确认；10:00 郑直考核，10:05 通过（首项结果当日可知）
    set_now(conn, D(0, 9, 10))
    lr1 = register_learning(conn, miao, {
        "enrollment_id": en_miao, "module_key": "KM-01", "kind": "initial",
        "mentor_id": "emp-chen", "duration_minutes": 10, "completed_clock_min": D(0, 9, 10)},
        now=D(0, 9, 10))
    confirm_learning(conn, chen, lr1["learning"]["id"], "学习步骤齐全，确认完成", now=D(0, 9, 11))
    set_now(conn, D(0, 10, 0))
    s1 = schedule_exam(conn, gu, {
        "enrollment_id": en_miao, "module_key": "KM-01", "examiner_id": "emp-zheng",
        "scheduled_start_min": D(0, 10, 0)}, now=D(0, 10, 0))["session"]
    set_now(conn, D(0, 10, 5))
    r1 = record_exam_result(conn, zheng, s1["id"],
                            {"verdict": "pass", "observations": all_ok("KM-01")}, now=D(0, 10, 5))
    # 重复签通过：同一考官对同一场次再次提交 -> 幂等
    r1_dup = record_exam_result(conn, zheng, s1["id"],
                                {"verdict": "pass", "observations": all_ok("KM-01")}, now=D(0, 10, 6))
    log("miao-KM01-pass", code=s1["code"], at=D(0, 10, 5), idempotent_replay=bool(r1_dup.get("idempotent")))

    # 第2日 KM-02：学习 09:10 完成；10:00 首考，温控偏差未复校 -> 退回
    set_now(conn, D(1, 9, 10))
    lr2 = register_learning(conn, miao, {
        "enrollment_id": en_miao, "module_key": "KM-02", "kind": "initial",
        "mentor_id": "emp-chen", "duration_minutes": 10, "completed_clock_min": D(1, 9, 10)},
        now=D(1, 9, 10))
    confirm_learning(conn, chen, lr2["learning"]["id"], now=D(1, 9, 11))
    set_now(conn, D(1, 10, 0))
    s2 = schedule_exam(conn, gu, {
        "enrollment_id": en_miao, "module_key": "KM-02", "examiner_id": "emp-zheng",
        "scheduled_start_min": D(1, 10, 0)}, now=D(1, 10, 0))["session"]
    km02_steps = steps_of("KM-02")
    obs_fail = [{"step_id": r["id"], "result": "ok", "note": ""} for r in km02_steps]
    # 第 2 步（温控，critical）记录 issue
    obs_fail[1] = {"step_id": km02_steps[1]["id"], "result": "issue",
                   "note": "实测 183℃ 偏差 +3℃，学员未按规程复校即继续"}
    set_now(conn, D(1, 10, 5))
    r2 = record_exam_result(conn, zheng, s2["id"], {
        "verdict": "return", "observations": obs_fail,
        "return_reason": "温控读数超 ±2℃ 未复校（KM-02 步骤2 关键项），需补学温控复校后补考"}, now=D(1, 10, 5))
    log("miao-KM02-first-return", code=s2["code"], at=D(1, 10, 5), reason=r2["session"]["return_reason"])

    # 第3日 KM-03：学习 09:10；10:00 郑直考核通过 10:05（其第3日签署，后续被追溯复核）
    set_now(conn, D(2, 9, 10))
    lr3 = register_learning(conn, miao, {
        "enrollment_id": en_miao, "module_key": "KM-03", "kind": "initial",
        "mentor_id": "emp-chen", "duration_minutes": 10, "completed_clock_min": D(2, 9, 10)},
        now=D(2, 9, 10))
    confirm_learning(conn, chen, lr3["learning"]["id"], now=D(2, 9, 11))
    set_now(conn, D(2, 10, 0))
    s3 = schedule_exam(conn, gu, {
        "enrollment_id": en_miao, "module_key": "KM-03", "examiner_id": "emp-zheng",
        "scheduled_start_min": D(2, 10, 0)}, now=D(2, 10, 0))["session"]
    set_now(conn, D(2, 10, 5))
    r3 = record_exam_result(conn, zheng, s3["id"],
                            {"verdict": "pass", "observations": all_ok("KM-03")}, now=D(2, 10, 5))
    log("miao-KM03-pass-by-zheng-day2", code=s3["code"], session_id=s3["id"], at=D(2, 10, 5))

    # 冲突演示：让 KM-01 的导师陈岸担任该模块新场次考官 -> 必须 409（剧本捕获，不中断编排）
    conflict = None
    try:
        set_now(conn, D(3, 11, 0))
        schedule_exam(conn, gu, {
            "enrollment_id": en_miao, "module_key": "KM-01", "examiner_id": "emp-chen",
            "scheduled_start_min": D(3, 11, 0)}, now=D(3, 11, 0))
        conflict = {"blocked": False}
    except Exception as e:  # HTTPException
        detail = getattr(e, "detail", {})
        conflict = {"blocked": True, "code": detail.get("code") if isinstance(detail, dict) else None,
                    "message": detail.get("message") if isinstance(detail, dict) else str(e)}
    log("mentor-examiner-conflict-demo", **(conflict or {}))

    # 第4日 KM-02 补学 10 分钟（09:00–09:10），导师确认；复考改由严瑾（非首考考官郑直）
    set_now(conn, D(3, 9, 10))
    lr2b = register_learning(conn, miao, {
        "enrollment_id": en_miao, "module_key": "KM-02", "kind": "remedial",
        "mentor_id": "emp-chen", "duration_minutes": 10, "completed_clock_min": D(3, 9, 10),
        "note": "针对温控复校薄弱项补学"}, now=D(3, 9, 10))
    confirm_learning(conn, chen, lr2b["learning"]["id"], "补学完成，温控复校流程已演练", now=D(3, 9, 11))
    set_now(conn, D(3, 10, 0))
    s2r = schedule_exam(conn, gu, {
        "enrollment_id": en_miao, "module_key": "KM-02", "examiner_id": "emp-yan",
        "scheduled_start_min": D(3, 10, 0)}, now=D(3, 10, 0))["session"]
    set_now(conn, D(3, 10, 5))
    r2r = record_exam_result(conn, yan, s2r["id"],
                             {"verdict": "pass", "observations": all_ok("KM-02"),
                              "note": "复校动作正确"}, now=D(3, 10, 5))
    t_activate = D(3, 10, 5)  # 第4日周四 10:05 —— 三模块齐套，v1 资格此刻激活
    q_v1 = r2r.get("qualification")
    log("miao-KM02-retake-pass-by-yan", code=s2r["code"], at=t_activate,
        qualification_code=q_v1["code"] if q_v1 else None,
        activation_min=q_v1["activated_clock_min"] if q_v1 else None)

    # ---------- 资格生效与换班批准同刻：导师陈岸的周五 14-22 后厨班代给苗芽，时钟保持 4925 ----------
    set_now(conn, t_activate)
    swap1 = services.create_swap(conn, chen, {
        "kind": "delegate", "orig_shift_id": "sh-fri-kit-chen",
        "replacement_employee_id": "emp-miao"})
    services.consent_swap(conn, miao, swap1["id"], "consent", "三个模块均已有效通过，我承接周五后厨班")
    appr1 = services.approve_swap(conn, zhou, swap1["id"],
                                  "苗芽 KM-01/KM-02复考/KM-03 证据齐套且资格于同一时刻激活，批准代班")
    t_approve = appr1["decided_clock_min"]
    log("same-moment-qualification-and-swap",
        swap_code=appr1["code"], activation_min=t_activate, approve_min=t_approve,
        same_minute=(t_activate == t_approve),
        shift_id="sh-fri-kit-chen", new_assignee="emp-miao")

    # ---------- 第5日周五 08:30 标准升级 v2：新增 KM-04 安全确认 ----------
    t_v2 = D(4, 8, 30)
    set_now(conn, t_v2)
    v2 = upgrade_safety_standard(conn, gu, "post-kitchen", now=t_v2)["standard"]
    cov = declare_coverage(conn, gu, v2["id"], [
        {"module_key": "KM-01", "covered": True, "source_standard_id": "std-post-kitchen-v1",
         "source_module_key": "KM-01",
         "rationale": "v2 的 KM-01 文本步骤、观察点与判定条件与 v1 逐条一致，苗芽/童同的 v1 通过证据可覆盖"},
        {"module_key": "KM-02", "covered": True, "source_standard_id": "std-post-kitchen-v1",
         "source_module_key": "KM-02",
         "rationale": "KM-02 内容未变；苗芽以第4日严瑾复考通过证据为准，童同的 v1 KM-02 通过同样覆盖"},
        {"module_key": "KM-03", "covered": True, "source_standard_id": "std-post-kitchen-v1",
         "source_module_key": "KM-03",
         "rationale": "KM-03 步骤与判定未变，v1 通过证据形式上覆盖；但若证据所在场次进入复核则暂不可用"},
        {"module_key": "KM-04", "covered": False, "source_standard_id": "std-post-kitchen-v1",
         "source_module_key": "KM-04",
         "rationale": "KM-04 是新增安全确认（急停/燃气/双人复述），v1 没有对应操作文本与观察记录；"
                      "不得仅把旧模块改名或改标题视为已覆盖，所有员工须补学补考 KM-04"},
    ], now=t_v2 + 1)["standard"]
    log("standard-v2-published", standard_id=v2["id"], at=t_v2,
        coverage=[(c["module_key"], c["covered"]) for c in cov["coverage"]])

    # 童同按 v2 模块考 KM-03（与她 v1 的 KM-01/02 形成多标准混合）；KM-04 尚未学
    set_now(conn, D(4, 8, 50))
    lr_t3 = register_learning(conn, tong, {
        "enrollment_id": en_tong, "module_key": "KM-03", "kind": "initial",
        "mentor_id": "emp-chen", "duration_minutes": 10, "completed_clock_min": D(4, 8, 50)},
        now=D(4, 8, 50))
    confirm_learning(conn, chen, lr_t3["learning"]["id"], now=D(4, 8, 51))
    set_now(conn, D(4, 8, 55))
    s_t3 = schedule_exam(conn, gu, {
        "enrollment_id": en_tong, "module_key": "KM-03", "examiner_id": "emp-yan",
        "scheduled_start_min": D(4, 8, 55)}, now=D(4, 8, 55))["session"]
    set_now(conn, D(4, 9, 0))
    rec_t3 = record_exam_result(conn, yan, s_t3["id"],
                                {"verdict": "pass", "observations": all_ok("KM-03", v2["id"])},
                                now=D(4, 9, 0))
    log("tong-KM03-under-v2-mixed-standards", code=s_t3["code"], at=D(4, 9, 0),
        readiness_ready=bool(rec_t3.get("readiness") and rec_t3["readiness"]["ready"]),
        missing=rec_t3.get("readiness", {}).get("missing_keys") if rec_t3.get("readiness") else None)

    # ---------- 主管安排替换：周五班现归苗芽，v2 缺 KM-04 -> 代给备用 G（持后厨技能） ----------
    set_now(conn, D(4, 9, 5))
    swap2 = services.create_swap(conn, miao, {
        "kind": "delegate", "orig_shift_id": "sh-fri-kit-chen",
        "replacement_employee_id": "emp-g"})
    services.consent_swap(conn, g, swap2["id"], "consent", "我持后厨岗位技能，可接替周五班")
    appr2 = services.approve_swap(conn, zhou, swap2["id"],
                                  "新标准安全模块未补齐，先安排钱七替换周五已发布班；苗芽随后完成 KM-04 与复核模块补考")
    log("friday-shift-replaced-to-G", swap_code=appr2["code"], at=appr2["decided_clock_min"],
        shift_id="sh-fri-kit-chen", new_assignee="emp-g")

    # ---------- 考官回溯无效：郑直第3日（周三 day_index=2）资格无效 -> 其当日 M3 签署进复核 ----------
    t_rev = D(4, 9, 20)
    set_now(conn, t_rev)
    inv = invalidate_examiner_day(conn, gu, {
        "examiner_id": "emp-zheng", "post_id": "post-kitchen", "day_index": 2,
        "reason": "复查确认郑直周三（第3日）考核时段的考官授权不在有效期内（虚构），其当日签署结果须复核"},
        now=t_rev)
    log("examiner-day-invalidated", review_code=inv["review"]["code"], at=t_rev,
        located=[(s["code"], s["employee_name"], s["module_key"], s["verdict"]) for s in inv["located_sessions"]],
        affected_qualifications=inv["affected_qualification_ids"])

    conn.commit()
    ov = overview(conn)
    return {
        "ok": True,
        "clock": ov["clock"],
        "sample": {
            "learn_minutes_each": 10,
            "learn_days": ["第1日(周一)", "第2日(周二)", "第3日(周三)"],
            "exam_minutes_each": 5, "entry_prep_minutes": ENTRY_PREP_MIN,
            "module_route_examiner_minutes": 3 * (5 + ENTRY_PREP_MIN),
            "module_route_entries": 3,
            "unified_route_minutes": 3 * 5 + ENTRY_PREP_MIN,
            "unified_route_entries": 1,
            "deadline_day": "第5日(周五)",
            "miao_m2_retake_day": "第4日(周四)",
        },
        "timeline": report["steps"],
        "counts": ov["counts"],
        "open_reviews": [r["code"] for r in ov["open_reviews"]],
        "affected_shifts": [{"code": s["code"], "assignee": s["assignee_name"],
                            "reasons": s["gate"]["message"]} for s in ov["affected_shifts"]],
        "workload_by_examiner": ov["workload"]["by_examiner"],
        "note": "剧本结束于复核开放态：苗芽 v1 资格因 KM-03 证据复核暂停、v2 尚缺 KM-04；"
                "W2 周一后厨班仍显示资格待核；周五班已替换给 G。可在页面/验证脚本中继续复核结案与补考。",
    }
