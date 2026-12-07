#!/usr/bin/env python3
"""岗位带教与资格取得 —— 端到端验证脚本（仅用 Python 标准库）。

用法：
    python3 scripts/verify_training_e2e.py                 # 默认 http://127.0.0.1:8000
    BASE=http://127.0.0.1:8000 python3 scripts/verify_training_e2e.py

流程（全部走真实 HTTP 接口，时钟用公司整数分钟坐标推进）：
  A. 基线目录：v1 三模块/9 步骤、三名考官资格、两名学员报名；工时路线对比 30 vs 20；
  B. 苗芽主线（分模块随学随考）：M1 通过 + 重复签幂等 + 导师自确认被拒 + 无资格考官被拒
     + 导师=考官同人 409 + 非指定考官录入 403；
  C. M2 首考：矛盾判定（通过却有 issue）422 -> 据实退回；M3 通过；
  D. M2 第4日补学、换考官（严瑾）复考通过 -> v1 资格在坐标 4925 激活；
     同一时钟分钟内陈岸→苗芽的周五后厨代班被主管批准（资格生效与换班批准同刻）；
  E. 发布 v2（新增 KM-04 安全确认）+ 负责人逐条覆盖判定：KM-01~03 覆盖、KM-04 不覆盖；
     苗芽生成缺 KM-04；两个未来后厨班显示资格待核；
  F. 主管安排替换：周五班苗芽→钱七（无培训足迹但有后厨技能）批准，该班移出待核；
  G. 郑直第3日资格被确认无效：定位其当日签署的 EX-003（苗芽 KM-03）进复核 RV-001，
     v1 资格转 evidence_review；郑直账号仍可登录（不以停账号代替定位结果）；
  H. 复核不通过 -> EX-003 作废、v1 资格 suspended；苗芽补学补考 KM-03（按 v2）+ KM-04，
     严瑾主考 -> v2 资格激活；W2 周一班不再 QUALIFICATION_PENDING；历史记录全部保留；
  I. 权限：员工不能发布标准；
  J. 末尾调用 /api/training/showcase 留下全演示剧本态，并断言冲突/重复/同刻/混合标准/复核等
     剧本标记与汇总。

退出码 0 = 全部断言通过。
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request

BASE = os.environ.get("BASE", "http://127.0.0.1:8000").rstrip("/")
PASSWORD = "demo1234"

PASS = 0
FAIL = 0
FAILURES: list[str] = []


def check(cond: bool, label: str, detail: object = "") -> None:
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✅ {label}")
    else:
        FAIL += 1
        FAILURES.append(f"{label} :: {detail}")
        print(f"  ❌ {label}  | {detail}")


def TM(day: int, hour: int, minute: int = 0) -> int:
    return day * 1440 + hour * 60 + minute


def call(method: str, path: str, body: dict | None = None, token: str | None = None):
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=40) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            payload = raw
        return e.code, payload
    except Exception as e:  # 连接级错误
        return 0, {"_transport_error": repr(e)}


def detail_of(resp) -> dict:
    data = resp[1]
    if isinstance(data, dict) and isinstance(data.get("detail"), dict):
        return data["detail"]
    if isinstance(data, dict):
        return data
    return {"code": "UNKNOWN", "message": str(data)}


def login(no: str) -> str:
    st, data = call("POST", "/api/auth/login", {"employee_no": no, "password": PASSWORD})
    assert st == 200, f"登录 {no} 失败: {st} {data}"
    return data["token"]


def section(title: str) -> None:
    print("\n" + "=" * 78)
    print(title)
    print("=" * 78)


def steps_map(ov: dict, standard_id: str, key: str) -> list[dict]:
    std = next(s for s in ov["standards"] if s["id"] == standard_id)
    mod = next(m for m in std["modules"] if m["module_key"] == key)
    return mod["steps"]


def all_ok_obs(steps: list[dict]) -> list[dict]:
    return [{"step_id": s["id"], "result": "ok", "note": "操作与观察一致"} for s in steps]


def main() -> int:
    print(f"验证目标：{BASE}")
    st, health = call("GET", "/api/health")
    check(st == 200 and health.get("ok") is True, "健康检查", (st, health))

    lin0 = login("S001")
    st, data = call("POST", "/api/demo/reset", {}, lin0)
    check(st == 200 and data.get("ok") is True, "重置为种子基线", (st, data))

    T = {no: login(no) for no in ("S001", "S002", "S003", "S004", "S107",
                                  "S109", "S110", "S111", "S112")}
    lin, zhou, chen, gu, g = T["S001"], T["S002"], T["S003"], T["S004"], T["S107"]
    zheng, yan, miao, tong = T["S109"], T["S110"], T["S111"], T["S112"]

    # ------------------------------------------------------------ A. 基线目录与工时对比
    section("A. 培训计划基线：v1 三模块文本步骤、考官资格、报名、工时路线对比")
    st, ov0 = call("GET", "/api/training/overview", token=lin)
    check(st == 200, "读取培训总览", st)
    check(len(ov0["standards"]) == 1 and ov0["standards"][0]["version"] == 1
          and ov0["standards"][0]["status"] == "active", "仅 v1 标准且为适用标准",
          [(s["id"], s["version"], s["status"]) for s in ov0["standards"]])
    v1 = ov0["standards"][0]["id"]
    v1_mods = {m["module_key"]: m for m in ov0["standards"][0]["modules"]}
    check(set(v1_mods) == {"KM-01", "KM-02", "KM-03"}, "v1 恰有 KM-01/02/03 三个必需模块",
          list(v1_mods))
    check(all(len(m["steps"]) == 3 for m in v1_mods.values()), "每模块 3 条虚构设备操作文本步骤+观察判定",
          {k: len(m["steps"]) for k, m in v1_mods.items()})
    check(any(s["critical"] for m in v1_mods.values() for s in m["steps"]), "步骤含关键判定项", "")
    eq_examiners = {q["employee_id"] for q in ov0["examiner_qualifications"]
                    if q["post_id"] == "post-kitchen" and q["status"] == "active"}
    check({"emp-zheng", "emp-yan", "emp-chen"} <= eq_examiners,
          "郑直/严谨/陈岸均持有覆盖后厨的考官资格", eq_examiners)
    enr = {e["employee_id"]: e["id"] for e in ov0["enrollments"]}
    en_miao, en_tong = enr.get("emp-miao"), enr.get("emp-tong")
    check(bool(en_miao) and bool(en_tong), "苗芽、童同已有后厨报名", enr)
    cmp_ = ov0["workload"]["organization_compare"]
    check(cmp_["module_route"]["entries"] == 3 and cmp_["module_route"]["total_minutes"] == 30
          and cmp_["module_route"]["exam_minutes"] == 15 and cmp_["module_route"]["prep_minutes"] == 15,
          "分模块三次入场：3×(5考核+5准备)=30 分钟考官工时", cmp_["module_route"])
    check(cmp_["unified_route"]["entries"] == 1 and cmp_["unified_route"]["total_minutes"] == 20
          and cmp_["unified_route"]["exam_minutes"] == 15 and cmp_["unified_route"]["prep_minutes"] == 5,
          "统一一次：1×(15考核+5准备)=20 分钟（少一次入场≠少考模块）", cmp_["unified_route"])

    # 权限：员工不能发布标准
    st, d = call("POST", "/api/training/standards/upgrade-safety", {}, miao)
    check(st == 403 and detail_of((st, d))["code"] == "FORBIDDEN_ROLE",
          "员工调用标准发布接口被 403", (st, detail_of((st, d)).get("code")))

    # ------------------------------------------------------------ B. M1 学习/约考/通过/冲突
    section("B. 苗芽 KM-01：学员登记学习→导师确认；无资格考官/导师同人/越权判定均被拒；重复签幂等")
    call("POST", "/api/clock/set", {"now_min": TM(0, 9, 10)}, lin)
    st, lr1 = call("POST", "/api/training/learning", {
        "employee_id": "emp-miao", "post_id": "post-kitchen", "module_key": "KM-01",
        "kind": "initial", "mentor_id": "emp-chen", "duration_minutes": 10,
        "completed_clock_min": TM(0, 9, 10)}, miao)
    check(st == 201 and lr1["learning"]["status"] == "registered", "苗芽登记 KM-01 初学 10 分钟", (st, lr1))
    lr1id = lr1["learning"]["id"]
    st, d = call("POST", f"/api/training/learning/{lr1id}/confirm", {"note": "我自己确认"}, miao)
    check(st == 403 and detail_of((st, d))["code"] == "NOT_THE_MENTOR",
          "学员不能替代导师确认学习完成", (st, detail_of((st, d)).get("code")))
    st, cf1 = call("POST", f"/api/training/learning/{lr1id}/confirm", {"note": "学习步骤齐全"}, chen)
    check(st == 200 and cf1["learning"]["status"] == "confirmed"
          and cf1["learning"]["mentor_confirmed_clock_min"] == TM(0, 9, 10),
          "导师陈岸确认 KM-01 学习完成（只确认学习事实）", (st, cf1 if st != 200 else cf1["learning"]))

    call("POST", "/api/clock/set", {"now_min": TM(0, 10, 0)}, lin)
    st, d = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-01", "examiner_id": "emp-miao",
        "scheduled_start_min": TM(0, 10, 0)}, gu)
    check(st == 422 and detail_of((st, d))["code"] == "EXAMINER_NOT_QUALIFIED",
          "无考官资格的苗芽不能担任考官（考官资格须覆盖考核时段）", (st, detail_of((st, d)).get("code")))

    st, d = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-01", "examiner_id": "emp-chen",
        "scheduled_start_min": TM(0, 10, 30)}, gu)
    dd = detail_of((st, d))
    check(st == 409 and dd["code"] == "MENTOR_EXAMINER_CONFLICT",
          "陈岸是 KM-01 导师又被安排为考官：409 同人冲突", (st, dd.get("code"), dd.get("message")))

    st, s1 = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-01", "examiner_id": "emp-zheng",
        "scheduled_start_min": TM(0, 10, 0)}, gu)
    check(st == 201 and s1["session"]["code"] == "EX-001" and s1["session"]["attempt_no"] == 1
          and s1["session"]["entry_minutes"] == 10, "郑直获约 KM-01 首考 EX-001（考核5+准备5）",
          (st, s1 if st != 201 else s1["session"].get("code")))
    s1id = s1["session"]["id"]

    call("POST", "/api/clock/set", {"now_min": TM(0, 10, 5)}, lin)
    obs1 = all_ok_obs(steps_map(ov0, v1, "KM-01"))
    st, r1 = call("POST", f"/api/training/sessions/{s1id}/result",
                  {"verdict": "pass", "observations": obs1}, zheng)
    check(st == 200 and r1["session"]["verdict"] == "pass" and r1["qualification"] is None
          and r1["readiness"]["ready"] is False, "郑直按 3 步骤观察判 KM-01 通过；模块未齐不激活资格",
          (st, r1.get("session", {}).get("verdict") if isinstance(r1, dict) else r1))
    st, r1dup = call("POST", f"/api/training/sessions/{s1id}/result",
                     {"verdict": "pass", "observations": obs1}, zheng)
    check(st == 200 and r1dup.get("idempotent") is True and r1dup["session"]["id"] == s1id,
          "重复签通过被幂等忽略：同场次同证据，不产生第二条结果", (st, r1dup.get("idempotent")))
    st, d = call("POST", f"/api/training/sessions/{s1id}/result",
                 {"verdict": "pass", "observations": obs1}, miao)
    check(st == 403 and detail_of((st, d))["code"] == "NOT_THE_EXAMINER",
          "非指定考官苗芽录入判定被 403", (st, detail_of((st, d)).get("code")))

    # ------------------------------------------------------------ C. M2 首考失败
    section("C. 苗芽 KM-02（第2日）：矛盾判定拦截 → 逐步骤据实退回，缺口可查")
    call("POST", "/api/clock/set", {"now_min": TM(1, 9, 10)}, lin)
    st, lr2 = call("POST", "/api/training/learning", {
        "employee_id": "emp-miao", "post_id": "post-kitchen", "module_key": "KM-02",
        "kind": "initial", "mentor_id": "emp-chen", "duration_minutes": 10,
        "completed_clock_min": TM(1, 9, 10)}, miao)
    check(st == 201, "苗芽第2日学完 KM-02（10 分钟）", st)
    call("POST", f"/api/training/learning/{lr2['learning']['id']}/confirm", {"note": ""}, chen)

    call("POST", "/api/clock/set", {"now_min": TM(1, 10, 0)}, lin)
    st, s2 = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-02", "examiner_id": "emp-zheng",
        "scheduled_start_min": TM(1, 10, 0)}, gu)
    check(st == 201 and s2["session"]["code"] == "EX-002", "KM-02 首考 EX-002 约给郑直", st)
    s2id = s2["session"]["id"]
    km02_steps = steps_map(ov0, v1, "KM-02")
    obs_bad = all_ok_obs(km02_steps)
    obs_bad[1] = {"step_id": km02_steps[1]["id"], "result": "issue",
                  "note": "实测 183℃ 偏差 +3℃，未按规程复校"}
    call("POST", "/api/clock/set", {"now_min": TM(1, 10, 5)}, lin)
    st, d = call("POST", f"/api/training/sessions/{s2id}/result",
                 {"verdict": "pass", "observations": obs_bad}, zheng)
    check(st == 422 and detail_of((st, d))["code"] == "PASS_HAS_ISSUES",
          "存在 issue 观察项却判通过：服务端拒绝矛盾总评", (st, detail_of((st, d)).get("code")))
    st, r2 = call("POST", f"/api/training/sessions/{s2id}/result", {
        "verdict": "return", "observations": obs_bad,
        "return_reason": "温控偏差超 ±2℃ 未复校（步骤2 关键项），补学后补考"}, zheng)
    check(st == 200 and r2["session"]["verdict"] == "return"
          and any(o["result"] == "issue" and o["seq"] == 2 for o in r2["session"]["observations"]),
          "KM-02 首考据实退回并保留步骤级观察记录", (st, r2.get("session", {}).get("verdict")))

    # ------------------------------------------------------------ D. M3 通过 + M2 补学复考 + 同刻
    section("D. 第3日 KM-03 通过；第4日 KM-02 补学并换考官复考 → v1 资格激活；换班批准同刻")
    call("POST", "/api/clock/set", {"now_min": TM(2, 9, 10)}, lin)
    st, lr3 = call("POST", "/api/training/learning", {
        "employee_id": "emp-miao", "post_id": "post-kitchen", "module_key": "KM-03",
        "kind": "initial", "mentor_id": "emp-chen", "duration_minutes": 10,
        "completed_clock_min": TM(2, 9, 10)}, miao)
    check(st == 201, "苗芽第3日学完 KM-03", st)
    call("POST", f"/api/training/learning/{lr3['learning']['id']}/confirm", {}, chen)
    call("POST", "/api/clock/set", {"now_min": TM(2, 10, 0)}, lin)
    st, s3 = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-03", "examiner_id": "emp-zheng",
        "scheduled_start_min": TM(2, 10, 0)}, gu)
    check(st == 201 and s3["session"]["code"] == "EX-003", "KM-03 首考 EX-003（郑直第3日签署，后被复核）", st)
    s3id = s3["session"]["id"]
    call("POST", "/api/clock/set", {"now_min": TM(2, 10, 5)}, lin)
    st, r3 = call("POST", f"/api/training/sessions/{s3id}/result",
                  {"verdict": "pass", "observations": all_ok_obs(steps_map(ov0, v1, "KM-03"))}, zheng)
    check(st == 200 and r3["readiness"]["failed_keys"] == ["KM-02"]
          and set(r3["readiness"]["passed_keys"]) == {"KM-01", "KM-03"},
          "M2 未过期间：M1/M3 有效通过、M2 明确失败，部分通过不激活全岗资格",
          r3.get("readiness", {}).get("failed_keys"))

    call("POST", "/api/clock/set", {"now_min": TM(3, 9, 10)}, lin)
    st, lr2b = call("POST", "/api/training/learning", {
        "employee_id": "emp-miao", "post_id": "post-kitchen", "module_key": "KM-02",
        "kind": "remedial", "mentor_id": "emp-chen", "duration_minutes": 10,
        "completed_clock_min": TM(3, 9, 10), "note": "针对温控复校补学"}, miao)
    check(st == 201 and lr2b["learning"]["kind"] == "remedial", "第4日 KM-02 补学登记（只补失败范围）", st)
    call("POST", f"/api/training/learning/{lr2b['learning']['id']}/confirm", {"note": "复校流程已演练"}, chen)
    call("POST", "/api/clock/set", {"now_min": TM(3, 10, 0)}, lin)
    st, s2r = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-02", "examiner_id": "emp-yan",
        "scheduled_start_min": TM(3, 10, 0)}, gu)
    check(st == 201 and s2r["session"]["code"] == "EX-004" and s2r["session"]["attempt_no"] == 2
          and s2r["session"]["round_kind"] == "retake" and s2r["session"]["examiner_id"] == "emp-yan",
          "KM-02 补考 EX-004：第2次、改由考官严谨（补考中改考官）", s2r.get("session", {}).get("code"))
    s2rid = s2r["session"]["id"]
    T_ACT = TM(3, 10, 5)  # 第4日周四 10:05
    call("POST", "/api/clock/set", {"now_min": T_ACT}, lin)
    st, r2r = call("POST", f"/api/training/sessions/{s2rid}/result",
                   {"verdict": "pass", "observations": all_ok_obs(km02_steps)}, yan)
    check(st == 200 and r2r["session"]["verdict"] == "pass"
          and r2r["qualification"] is not None and r2r["qualification"]["code"] == "QF-S111-KITCHEN-V1"
          and r2r["qualification"]["activated_clock_min"] == T_ACT
          and r2r["readiness"]["ready"] is True,
          "KM-02 复考通过后三模块在同一 v1 标准下齐套，资格于坐标 4925 激活（原 M1/M3 记录保留）",
          (st, r2r.get("qualification")))
    q_v1_id = r2r["qualification"]["id"]

    # 同刻换班：陈岸（周五班 W1-FRI-K2-CHEN 原责任人）→ 苗芽 单向代班；时钟保持 T_ACT
    st, sw = call("POST", "/api/swaps", {
        "kind": "delegate", "orig_shift_id": "sh-fri-kit-chen",
        "replacement_employee_id": "emp-miao"}, chen)
    check(st == 201 and sw["status"] == "consulting" and sw["code"] == "SW-001",
          "陈岸发起周五后厨班代给苗芽（培训剧本内 SW-001）", (st, sw.get("code") if isinstance(sw, dict) else sw))
    swid = sw["id"]
    st, cok = call("POST", f"/api/swaps/{swid}/consent",
                    {"decision": "consent", "note": "三模块已通过，我承接"}, miao)
    check(st == 200, "苗芽同意代班", st)
    st, appr = call("POST", f"/api/swaps/{swid}/approve",
                     {"reason": "资格刚于同刻激活，证据齐套，批准"}, zhou)
    check(st == 200 and appr["status"] == "approved", "主管批准代班", (st, detail_of((st, appr))))
    check(appr["decided_clock_min"] == T_ACT,
          f"换班批准时刻 {appr.get('decided_clock_min')} 与资格激活时刻 {T_ACT} 同刻",
          (appr.get("decided_clock_min"), T_ACT))
    st, wk0 = call("GET", "/api/schedule/week?week=0", token=lin)
    fri = next(s for s in wk0["shifts"] if s["id"] == "sh-fri-kit-chen")
    check(fri["assignee_id"] == "emp-miao", "同刻生效后周五班责任人为苗芽", fri["assignee_name"])

    # ------------------------------------------------------------ E. v2 升级与覆盖判定
    section("E. 标准新增安全确认 v2：负责人逐条声明覆盖；未覆盖者生成需补模块与待核未来班")
    T_V2 = TM(4, 8, 30)
    call("POST", "/api/clock/set", {"now_min": T_V2}, lin)
    st, up = call("POST", "/api/training/standards/upgrade-safety", {}, gu)
    check(st == 200 and up["standard"]["version"] == 2
          and {m["module_key"] for m in up["standard"]["modules"]} == {"KM-01", "KM-02", "KM-03", "KM-04"}
          and any(m["module_key"] == "KM-04" and m["is_new_in_version"] for m in up["standard"]["modules"]),
          "发布 v2：保留 KM-01~03 并新增 KM-04 急停与燃气双确认", (st, up if st != 200 else ""))
    v2 = up["standard"]["id"]
    st, cov = call("POST", f"/api/training/standards/{v2}/coverage", {"items": [
        {"module_key": "KM-01", "covered": True, "source_standard_id": v1, "source_module_key": "KM-01",
         "rationale": "步骤/观察/判定逐条一致，既有通过证据覆盖"},
        {"module_key": "KM-02", "covered": True, "source_standard_id": v1, "source_module_key": "KM-02",
         "rationale": "内容未变；苗芽以第4日复考通过为准"},
        {"module_key": "KM-03", "covered": True, "source_standard_id": v1, "source_module_key": "KM-03",
         "rationale": "内容未变，形式覆盖；证据若复核则暂不可用"},
        {"module_key": "KM-04", "covered": False, "source_standard_id": v1, "source_module_key": "KM-04",
         "rationale": "新增安全确认无对应文本步骤与观察记录，改标题不能使旧资格齐全，须补学补考"},
    ]}, gu)
    check(st == 200 and len(cov["standard"]["coverage"]) == 4
          and {c["module_key"]: c["covered"] for c in cov["standard"]["coverage"]}
          == {"KM-01": True, "KM-02": True, "KM-03": True, "KM-04": False},
          "负责人逐条覆盖判定：3 覆盖、KM-04 不覆盖（含理由）", (st, cov))

    st, ov1 = call("GET", "/api/training/overview", token=gu)
    miao_enr = next(e for e in ov1["enrollments"] if e["employee_id"] == "emp-miao")
    rd = miao_enr["readiness"]
    check(rd["standard_version"] == 2 and rd["ready"] is False and rd["missing_keys"] == ["KM-04"],
          "苗芽按适用标准 v2 计算：仅缺 KM-04（KM-01~03 经覆盖映射有效）",
          {k: rd[k] for k in ("ready", "missing_keys", "passed_keys")})
    qv1 = next(q for q in ov1["qualifications"] if q["id"] == q_v1_id)
    check(qv1["status"] == "active" and qv1["standard_status"] == "superseded",
          "v1 资格授予记录保留（历史生效），但其标准已被 v2 取代，不能覆盖新安全模块",
          (qv1["status"], qv1["standard_status"]))
    st, aff = call("GET", "/api/training/affected-shifts", token=lin)
    aff_codes = {s["code"]: s for s in aff["shifts"]}
    check("W1-FRI-K2-CHEN" in aff_codes and "W2-MON-K-MIAO" in aff_codes,
          "两个已发布未来班进入资格待核清单（周五班+下周一班）", list(aff_codes))
    fri_aff = aff_codes.get("W1-FRI-K2-CHEN", {})
    check("KM-04" in fri_aff.get("gate", {}).get("missing_keys", []),
          "周五待核班原因明确指向缺 KM-04（依据从真实记录算出）", fri_aff.get("gate"))

    # ------------------------------------------------------------ F. 主管安排替换
    section("F. 主管安排替换：周五班苗芽→钱七（有后厨技能的备用），替换后移出待核；不删班次")
    call("POST", "/api/clock/set", {"now_min": TM(4, 9, 5)}, lin)
    st, sw2 = call("POST", "/api/swaps", {
        "kind": "delegate", "orig_shift_id": "sh-fri-kit-chen",
        "replacement_employee_id": "emp-g"}, miao)
    check(st == 201 and sw2["code"] == "SW-002", "苗芽发起周五班代给钱七 SW-002", (st, sw2.get("code") if isinstance(sw2, dict) else sw2))
    sw2id = sw2["id"]
    st, _ = call("POST", f"/api/swaps/{sw2id}/consent", {"decision": "consent"}, g)
    check(st == 200, "钱七同意接替", st)
    st, appr2 = call("POST", f"/api/swaps/{sw2id}/approve",
                     {"reason": "新标准缺安全模块，先替换；苗芽完成补考后再排"}, zhou)
    check(st == 200 and appr2["status"] == "approved", "主管批准替换（整周规则+资格投影通过）",
          (st, detail_of((st, appr2))))
    st, aff2 = call("GET", "/api/training/affected-shifts", token=lin)
    aff2_codes = {s["code"] for s in aff2["shifts"]}
    check("W1-FRI-K2-CHEN" not in aff2_codes and "W2-MON-K-MIAO" in aff2_codes,
          "周五班已由合格备份承担、移出待核；下周一苗芽班仍待核（未静默删除任何班次）", aff2_codes)
    st, wk0b = call("GET", "/api/schedule/week?week=0", token=lin)
    fri2 = next(s for s in wk0b["shifts"] if s["id"] == "sh-fri-kit-chen")
    check(fri2["assignee_id"] == "emp-g" and fri2["status"] == "published",
          "周五班仍为已发布班次且责任人变为钱七", (fri2["assignee_id"], fri2["status"]))

    # ------------------------------------------------------------ G. 考官资格回溯无效
    section("G. 郑直第3日资格被确认无效：当日签署证据进复核、资格暂停；定位具体场次而非停账号")
    T_REV = TM(4, 9, 20)
    call("POST", "/api/clock/set", {"now_min": T_REV}, lin)
    st, inv = call("POST", "/api/training/examiner-invalidations", {
        "examiner_id": "emp-zheng", "day_index": 2, "post_id": "post-kitchen",
        "reason": "复查确认郑直周三（第3日）考核时段考官授权不在有效期（虚构）"}, gu)
    check(st == 201 and inv["review"]["code"] == "RV-001" and inv["review"]["status"] == "open",
          "登记考官当日无效并开立复核单 RV-001", (st, inv.get("review", {}).get("code") if isinstance(inv, dict) else inv))
    located = inv.get("located_sessions", [])
    check(any(s["id"] == s3id and s["code"] == "EX-003" for s in located),
          "系统定位到郑直第3日签署的 EX-003（苗芽 KM-03 通过），而不是只停用账号",
          [(s["code"], s["employee_name"], s["module_key"]) for s in located])
    rv_id = inv["review"]["id"]
    st, me_zheng = call("GET", "/api/auth/me", token=zheng)
    check(st == 200 and me_zheng["id"] == "emp-zheng", "郑直账号仍可登录（学习/签署事实保留，未以停账号代替定位）", st)
    st, ov2 = call("GET", "/api/training/overview", token=gu)
    qv1b = next(q for q in ov2["qualifications"] if q["id"] == q_v1_id)
    check(qv1b["status"] == "evidence_review" and qv1b["review_id"] == rv_id,
          "依赖 EX-003 的 v1 资格转为 evidence_review，不能继续用于新资格激活/排班", qv1b["status"])
    s3_now = next(s for s in ov2["sessions"] if s["id"] == s3id)
    check(s3_now["evidence_status"] == "under_review" and len(s3_now["observations"]) == 3,
          "EX-003 证据状态=复核中，逐步骤观察记录仍在", (s3_now["evidence_status"], len(s3_now["observations"])))
    miao_enr2 = next(e for e in ov2["enrollments"] if e["employee_id"] == "emp-miao")
    lr_count = len(miao_enr2["learning_records"])
    check(lr_count >= 4, "苗芽的学习事实（初学/补学/导师确认）全部保留", lr_count)
    st, aff3 = call("GET", "/api/training/affected-shifts", token=lin)
    w2 = next(s for s in aff3["shifts"] if s["code"] == "W2-MON-K-MIAO")
    check(set(w2["gate"]["review_keys"]) == {"KM-03"} and "KM-04" in w2["gate"]["missing_keys"],
          "W2 待核原因同时含 KM-03 证据复核与 KM-04 缺失", w2["gate"])

    # ------------------------------------------------------------ H. 复核不通过 + 补考 + v2 激活
    section("H. 复核不通过→旧证据作废；苗芽只补 KM-03/KM-04，历史记录不被一句重考抹去；v2 资格激活")
    st, rv = call("POST", f"/api/training/reviews/{rv_id}/resolve", {
        "decision": "overturn", "resolution": "当日考官资格无效属实，EX-003 不予维持，KM-03 须由有效考官重考"}, gu)
    check(st == 200 and rv["review"]["status"] == "overturned", "复核结案：证据不予维持", (st, rv.get("review", {}).get("status")))
    st, ov3 = call("GET", "/api/training/overview", token=gu)
    qv1c = next(q for q in ov3["qualifications"] if q["id"] == q_v1_id)
    s3_void = next(s for s in ov3["sessions"] if s["id"] == s3id)
    check(qv1c["status"] == "suspended", "v1 资格因关键证据作废而 suspended", qv1c["status"])
    check(s3_void["evidence_status"] == "voided" and s3_void["verdict"] == "pass",
          "EX-003 原通过记录保留但标记 voided（不删除、不伪装有效）", s3_void["evidence_status"])

    # KM-03 按 v2 模块补学 + 严瑾重考
    T_MAKE = TM(4, 10, 0)
    call("POST", "/api/clock/set", {"now_min": T_MAKE}, lin)
    st, lr3b = call("POST", "/api/training/learning", {
        "employee_id": "emp-miao", "post_id": "post-kitchen", "module_key": "KM-03",
        "kind": "remedial", "mentor_id": "emp-chen", "duration_minutes": 10,
        "completed_clock_min": T_MAKE, "note": "原证据复核作废，重新学习操作"}, miao)
    check(st == 201, "KM-03 补学登记（只处理作废范围）", st)
    call("POST", f"/api/training/learning/{lr3b['learning']['id']}/confirm", {}, chen)
    v2_km03_steps = steps_map(ov1, v2, "KM-03")
    st, s3b = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-03", "examiner_id": "emp-yan",
        "scheduled_start_min": TM(4, 10, 10)}, gu)
    check(st == 201 and s3b["session"]["standard_version"] == 2, "KM-03 重考场次针对适用标准 v2",
          (st, s3b.get("session", {}).get("standard_version")))
    s3bid = s3b["session"]["id"]
    call("POST", "/api/clock/set", {"now_min": TM(4, 10, 15)}, lin)
    st, r3b = call("POST", f"/api/training/sessions/{s3bid}/result",
                   {"verdict": "pass", "observations": all_ok_obs(v2_km03_steps)}, yan)
    check(st == 200 and r3b["session"]["verdict"] == "pass"
          and r3b["readiness"]["missing_keys"] == ["KM-04"],
          "KM-03 重考通过（v2 直接证据）；当前仅差新增 KM-04", (st, r3b.get("readiness", {}).get("missing_keys")))

    # KM-04 新安全确认：学习 + 考核
    call("POST", "/api/clock/set", {"now_min": TM(4, 11, 0)}, lin)
    st, lr4 = call("POST", "/api/training/learning", {
        "employee_id": "emp-miao", "post_id": "post-kitchen", "module_key": "KM-04",
        "kind": "initial", "mentor_id": "emp-chen", "duration_minutes": 10,
        "completed_clock_min": TM(4, 11, 0)}, miao)
    check(st == 201, "苗芽学习新增安全模块 KM-04", st)
    call("POST", f"/api/training/learning/{lr4['learning']['id']}/confirm", {}, chen)
    v2_km04_steps = steps_map(ov1, v2, "KM-04")
    check(len(v2_km04_steps) == 3 and sum(1 for s in v2_km04_steps if s["critical"]) >= 2,
          "KM-04 含急停/燃气等关键观察步骤", len(v2_km04_steps))
    st, s4 = call("POST", "/api/training/sessions", {
        "enrollment_id": en_miao, "module_key": "KM-04", "examiner_id": "emp-yan",
        "scheduled_start_min": TM(4, 11, 10)}, gu)
    check(st == 201, "KM-04 约考严瑾", st)
    s4id = s4["session"]["id"]
    call("POST", "/api/clock/set", {"now_min": TM(4, 11, 15)}, lin)
    st, r4 = call("POST", f"/api/training/sessions/{s4id}/result",
                  {"verdict": "pass", "observations": all_ok_obs(v2_km04_steps)}, yan)
    check(st == 200 and r4["readiness"]["ready"] is True
          and r4["qualification"] is not None and r4["qualification"]["code"] == "QF-S111-KITCHEN-V2"
          and r4["qualification"]["status"] == "active",
          "KM-04 通过后苗芽在同一适用标准 v2 下全部模块有效通过 → v2 岗位资格激活",
          (st, r4.get("qualification", {}).get("code") if isinstance(r4, dict) else r4))
    st, aff4 = call("GET", "/api/training/affected-shifts", token=lin)
    check(not any(s["code"] == "W2-MON-K-MIAO" for s in aff4["shifts"]),
          "v2 资格生效后 W2 周一后厨班移出资格待核", [s["code"] for s in aff4["shifts"]])
    st, wk1 = call("GET", "/api/schedule/week?week=1", token=lin)
    w2shift = next(s for s in wk1["shifts"] if s["id"] == "sh-w2-mon-k-miao")
    check("QUALIFICATION_PENDING" not in w2shift["issue_codes"],
          "下一周班表中 W2-MON-K-MIAO 不再带 QUALIFICATION_PENDING 问题", w2shift["issue_codes"])

    # 历史不被抹去：M2 首考退回 + 复考通过并存；KM-03 郑直 voided + 严瑾新通过并存
    st, ov4 = call("GET", "/api/training/overview", token=gu)
    miao_sessions = [s for s in ov4["sessions"] if s["employee_id"] == "emp-miao"]
    m2 = [s for s in miao_sessions if s["module_key"] == "KM-02"]
    check(any(s["code"] == "EX-002" and s["verdict"] == "return" for s in m2)
          and any(s["code"] == "EX-004" and s["verdict"] == "pass" and s["examiner_id"] == "emp-yan" for s in m2),
          "KM-02 首考退回(EX-002)与补学复考通过(EX-004)两条记录都在",
          [(s["code"], s["verdict"]) for s in m2])
    m3 = [s for s in miao_sessions if s["module_key"] == "KM-03"]
    check(any(s["code"] == "EX-003" and s["evidence_status"] == "voided" for s in m3)
          and any(s["round_kind"] == "retake" and s["verdict"] == "pass" and s["standard_version"] == 2
                  and s["examiner_id"] == "emp-yan" for s in m3),
          "KM-03 旧证据 voided 与 v2 重考通过并存，原通过未被一句重考抹去",
          [(s["code"], s["evidence_status"], s["verdict"], s["standard_version"]) for s in m3])
    wl = call("GET", "/api/training/workload", token=lin)[1]
    check(wl["total_entries"] == 6 and wl["total_examiner_minutes"] == 60,
          f"实际排考 6 个入场场次、考官工时合计 60 分钟（每次=考核5+准备5）",
          (wl["total_entries"], wl["total_examiner_minutes"]))
    by_ex = {x["examiner_id"]: x for x in wl["by_examiner"]}
    check(by_ex["emp-zheng"]["entries"] == 3 and by_ex["emp-zheng"]["total_minutes"] == 30
          and by_ex["emp-yan"]["entries"] == 3 and by_ex["emp-yan"]["total_minutes"] == 30,
          "考官工时按人统计：郑直 3 场 30 分（含退回场）、严谨 3 场 30 分",
          wl["by_examiner"])

    # ------------------------------------------------------------ J. 一键剧本态
    section("I. 一键培训演示剧本：重置并编排全部规定演示点，留下可浏览状态")
    st, sc = call("POST", "/api/training/showcase", {}, gu)
    check(st == 200 and sc.get("ok") is True and bool(sc.get("token")),
          "培训演示剧本执行成功并为操作者补发会话令牌", (st, sc if st != 200 else ""))
    tl = {s["step"]: s for s in sc.get("timeline", [])}
    check(tl.get("mentor-examiner-conflict-demo", {}).get("blocked") is True
          and tl["mentor-examiner-conflict-demo"].get("code") == "MENTOR_EXAMINER_CONFLICT",
          "剧本复现：考官与导师同人被拦截", tl.get("mentor-examiner-conflict-demo"))
    check(tl.get("miao-KM01-pass", {}).get("idempotent_replay") is True,
          "剧本复现：重复签通过幂等", tl.get("miao-KM01-pass"))
    sm = tl.get("same-moment-qualification-and-swap", {})
    check(sm.get("same_minute") is True and sm.get("activation_min") == 4925
          and sm.get("approve_min") == 4925 and sm.get("new_assignee") == "emp-miao",
          "剧本复现：资格生效与换班批准同刻（4925）", sm)
    cov_tl = dict(tl.get("standard-v2-published", {}).get("coverage", []))
    check(cov_tl.get("KM-04") is False and cov_tl.get("KM-01") is True,
          "剧本复现：多模块标准升级覆盖判定（KM-04 不覆盖）", cov_tl)
    check(tl.get("tong-KM03-under-v2-mixed-standards", {}).get("readiness_ready") is False
          and tl["tong-KM03-under-v2-mixed-standards"].get("missing") == ["KM-04"],
          "剧本复现：童同 v1/v2 多标准混合证据仍缺 KM-04，不自动获资格",
          tl.get("tong-KM03-under-v2-mixed-standards"))
    inv_tl = tl.get("examiner-day-invalidated", {})
    check(inv_tl.get("review_code") == "RV-001"
          and any(x[0] == "EX-005" and x[2] == "KM-03" for x in inv_tl.get("located", [])),
          "剧本复现：考官当日无效定位 EX-005（苗芽 KM-03）进复核", inv_tl)
    check(sc["counts"]["sessions"] == 7 and sc["counts"]["reviews_open"] == 1
          and sc["counts"]["affected_shifts"] == 1 and sc["counts"]["examiner_minutes"] == 70,
          "剧本终态计数：7 场次/1 开放复核/1 待核班/考官工时 70 分钟", sc["counts"])

    # 用剧本补发令牌读取终态总览（验证令牌可用 + 页面数据源完整）
    st, ovf = call("GET", "/api/training/overview", token=sc["token"])
    check(st == 200, "剧本补发令牌可读取培训总览", st)
    check(any(r["code"] == "RV-001" and r["status"] == "open" for r in ovf["reviews"]),
          "终态存在开放复核 RV-001", [r["code"] for r in ovf["reviews"]])
    w2f = next((s for s in ovf["affected_shifts"] if s["code"] == "W2-MON-K-MIAO"), None)
    check(w2f is not None and w2f["gate"]["review_keys"] == ["KM-03"]
          and "KM-04" in w2f["gate"]["missing_keys"],
          "终态受影响未来班 W2-MON-K-MIAO 带真实依据（复核+缺安全模块）",
          w2f["gate"] if w2f else None)
    tong_enr = next(e for e in ovf["enrollments"] if e["employee_id"] == "emp-tong")
    tong_states = {m["module_key"]: m for m in tong_enr["readiness"]["modules"]}
    tong_versions = {k: (m["evidence"] or {}).get("standard_version") for k, m in tong_states.items()
                    if m["state"] == "passed"}
    check(tong_versions.get("KM-01") == 1 and tong_versions.get("KM-02") == 1
          and tong_versions.get("KM-03") == 2,
          "童同通过证据跨 v1/v2 不同标准混合且被正确计算", tong_versions)
    failed_m2 = next(s for s in ovf["sessions"] if s["code"] == "EX-004" and s["employee_id"] == "emp-miao")
    check(failed_m2["verdict"] == "return" and any(o["result"] == "issue" for o in failed_m2["observations"]),
          "剧本中 M2 首考退回场次保留步骤级 issue 观察", failed_m2["code"])
    st, ev = call("GET", "/api/audit?limit=500", token=sc["token"])
    types = {e["type"] for e in ev["events"]}
    required = {"training.enrolled" if False else "training.learning_registered",
                "training.learning_confirmed", "training.exam_scheduled", "training.exam_passed",
                "training.exam_returned", "training.exam_sign_replay", "training.exam_conflict_blocked",
                "training.qualification_activated", "training.standard_published",
                "training.coverage_declared", "training.examiner_invalidated",
                "swap.created", "swap.consented", "swap.approved"}
    check(required <= types, "审计链覆盖学习/确认/约考/通过/退回/重复/冲突/激活/标准/覆盖/无效/换班",
          sorted(required - types))

    print("\n" + "#" * 78)
    print(f"培训资格验证完成：PASS={PASS}  FAIL={FAIL}")
    if FAILURES:
        print("失败项：")
        for f in FAILURES:
            print("  -", f)
    print("#" * 78)
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
