"""虚构门店种子数据。

演示周锚点：2026-12-07（周一）00:00 = 坐标 0；公司时钟初始为周一 08:00（480）。
人员用 A/B/C/D/E/F 代号命名，所有账号密码均为 demo1234。

班表设计（坐标见 timeutil.at）：
- A 周一 W1-MON-A（09-17 收银 8h）与 B 周一 W1-MON-B（13-21 后厨 8h）等长互换（剧本 R1）；
- A 周五 W1-FRI-A（09-17 收银）与 C 周五 W1-FRI-C（10-18 理货）等长互换（剧本 R2）；
- D 的 W1-TUE-NIGHT-D（周二22:00→周三06:00 跨午夜）与 W1-WED-EVE-D（周三16:00→周四00:00）
  间隔恰好 600 分钟（10 小时边界，合法）；
- E 的 W1-SUN-CROSS-E（周日22:00→周一06:00）跨公司周，周0 相交 120 分钟、周1 相交 360 分钟，
  E 周0 合计恰好 2400 分钟（40h 边界）；
- F 的 W1-EXPIRE-F（周二22:00→周三06:00 是草稿，F 的后厨技能周三 02:00（坐标3000）到期，
  资格在班中失效，用于演示岗位技能覆盖；
- F 的 W1-F-MON-K（周一10-14 后厨）被 [0,3000) 技能完整覆盖，用于单向代班+技能证据终判。
"""
from __future__ import annotations

import sqlite3

from .db import hash_password, new_id
from .serializers import scope_hash
from .timeutil import at
from .training_service import V1_MODULES

DEMO_PASSWORD = "demo1234"

# (id, 工号, 姓名, 角色)
EMPLOYEES = [
    ("emp-lin", "S001", "林知夏", "scheduler"),
    ("emp-zhou", "S002", "周砚", "supervisor"),
    ("emp-chen", "S003", "陈岸", "lead"),
    ("emp-gu", "S004", "顾培", "trainer"),
    ("emp-a", "S101", "沈一（A）", "employee"),
    ("emp-b", "S102", "韩二（B）", "employee"),
    ("emp-c", "S103", "楚三（C）", "employee"),
    ("emp-d", "S104", "孟四（D）", "employee"),
    ("emp-e", "S105", "许五（E）", "employee"),
    ("emp-f", "S106", "赵六（F）", "employee"),
    ("emp-g", "S107", "钱七（G·备用）", "employee"),
    ("emp-h", "S108", "孙八（H·备用）", "employee"),
    ("emp-zheng", "S109", "郑直（考官）", "employee"),
    ("emp-yan", "S110", "严谨（考官）", "employee"),
    ("emp-miao", "S111", "苗芽（新学员）", "employee"),
    ("emp-tong", "S112", "童同（学员）", "employee"),
]

STORE = ("store-1", "星桥社区店", "XQ-01", "虚构市星桥区梧桐路 17 号",
         "本门店、人员、班表均为虚构教学数据；规则为题目自定义，不代表真实劳动法规。")

POSTS = [
    ("post-cash", "store-1", "CASH", "收银岗"),
    ("post-kitchen", "store-1", "KITCHEN", "后厨岗"),
    ("post-floor", "store-1", "FLOOR", "理货岗"),
    ("post-lead", "store-1", "LEAD", "值班主管岗"),
]

# (employee_id, post_id, valid_from, valid_to or None, note)
SKILLS = [
    ("emp-a", "post-cash", 0, None, "全周有效"),
    ("emp-a", "post-kitchen", 0, None, "全周有效"),
    ("emp-a", "post-floor", 0, None, "全周有效（周五换班需要）"),
    ("emp-b", "post-cash", 0, None, "全周有效"),
    ("emp-b", "post-kitchen", 0, None, "全周有效"),
    ("emp-c", "post-cash", 0, None, "全周有效"),
    ("emp-c", "post-floor", 0, None, "全周有效"),
    ("emp-d", "post-cash", 0, None, "全周有效"),
    ("emp-d", "post-kitchen", 0, None, "全周有效（跨午夜夜班）"),
    ("emp-d", "post-floor", 0, None, "全周有效"),
    ("emp-e", "post-cash", 0, None, "全周有效"),
    ("emp-e", "post-floor", 0, None, "全周有效"),
    ("emp-f", "post-cash", 0, None, "全周有效"),
    ("emp-f", "post-floor", 0, None, "全周有效"),
    ("emp-f", "post-kitchen", 0, at(2, 2), "后厨资格周三 02:00 到期（中途到期演示）"),
    ("emp-g", "post-cash", 0, None, "备用员工，全岗位有效"),
    ("emp-g", "post-kitchen", 0, None, "备用员工，全岗位有效"),
    ("emp-g", "post-floor", 0, None, "备用员工，全岗位有效"),
    ("emp-h", "post-cash", 0, None, "备用员工，全岗位有效"),
    ("emp-h", "post-kitchen", 0, None, "备用员工，全岗位有效"),
    ("emp-h", "post-floor", 0, None, "备用员工，全岗位有效"),
    ("emp-chen", "post-lead", 0, None, "现场负责人"),
    ("emp-chen", "post-floor", 0, None, "全周有效"),
    ("emp-chen", "post-kitchen", 0, None, "现场负责人兼后厨应急顶岗（旧技能证据；培训冲突规则下不得考核本人带教模块）"),
    ("emp-zhou", "post-lead", 0, None, "主管"),
    ("emp-lin", "post-lead", 0, None, "排班员"),
]

# (id, code, employee_id, post_id, start, end, status)
SHIFTS = [
    # A：周一至周五各 8h，周合计 2400（40h）
    ("sh-mon-a", "W1-MON-A", "emp-a", "post-cash", at(0, 9), at(0, 17), "published"),
    ("sh-tue-a", "W1-TUE-A", "emp-a", "post-cash", at(1, 12), at(1, 20), "published"),
    ("sh-wed-a", "W1-WED-A", "emp-a", "post-cash", at(2, 9), at(2, 17), "published"),
    ("sh-thu-a", "W1-THU-A", "emp-a", "post-cash", at(3, 13), at(3, 21), "published"),
    ("sh-fri-a", "W1-FRI-A", "emp-a", "post-cash", at(4, 9), at(4, 17), "published"),
    # B：周一后厨 13-21；周二 07-15 与周一班末间隔恰好 600 分钟
    ("sh-mon-b", "W1-MON-B", "emp-b", "post-kitchen", at(0, 13), at(0, 21), "published"),
    ("sh-tue-b", "W1-TUE-B", "emp-b", "post-kitchen", at(1, 7), at(1, 15), "published"),
    ("sh-wed-b", "W1-WED-B", "emp-b", "post-cash", at(2, 10), at(2, 18), "published"),
    ("sh-thu-b", "W1-THU-B", "emp-b", "post-kitchen", at(3, 12), at(3, 20), "published"),
    ("sh-sat-b", "W1-SAT-B", "emp-b", "post-kitchen", at(5, 9), at(5, 17), "published"),
    # C
    ("sh-mon-c", "W1-MON-C", "emp-c", "post-floor", at(0, 8), at(0, 16), "published"),
    ("sh-tue-c", "W1-TUE-C", "emp-c", "post-floor", at(1, 8), at(1, 16), "published"),
    ("sh-wed-c", "W1-WED-C", "emp-c", "post-cash", at(2, 9), at(2, 17), "published"),
    ("sh-thu-c", "W1-THU-C", "emp-c", "post-floor", at(3, 8), at(3, 16), "published"),
    ("sh-fri-c", "W1-FRI-C", "emp-c", "post-floor", at(4, 10), at(4, 18), "published"),
    # D：跨午夜夜班 + 恰好 10h 休息的晚班
    ("sh-tue-night-d", "W1-TUE-NIGHT-D", "emp-d", "post-kitchen", at(1, 22), at(2, 6), "published"),
    ("sh-wed-eve-d", "W1-WED-EVE-D", "emp-d", "post-floor", at(2, 16), at(3, 0), "published"),
    # E：跨周班，周0 合计恰好 40h
    ("sh-mon-e", "W1-MON-E", "emp-e", "post-cash", at(0, 9), at(0, 17), "published"),
    ("sh-tue-e", "W1-TUE-E", "emp-e", "post-cash", at(1, 9), at(1, 17), "published"),
    ("sh-wed-e", "W1-WED-E", "emp-e", "post-cash", at(2, 9), at(2, 17), "published"),
    ("sh-thu-e", "W1-THU-E", "emp-e", "post-cash", at(3, 9), at(3, 17), "published"),
    ("sh-fri-e-short", "W1-FRI-E-SHORT", "emp-e", "post-cash", at(4, 10), at(4, 16), "published"),
    ("sh-sun-cross-e", "W1-SUN-CROSS-E", "emp-e", "post-cash", at(6, 22), at(7, 6), "published"),
    ("sh-mon-w2-e", "W2-MON-E", "emp-e", "post-cash", at(7, 16), at(7, 24), "published"),
    # F：周一短班（技能完整覆盖）；周二跨午夜草稿（技能中途到期）
    ("sh-f-mon-k", "W1-F-MON-K", "emp-f", "post-kitchen", at(0, 10), at(0, 14), "published"),
    ("sh-expire-f", "W1-EXPIRE-F", "emp-f", "post-kitchen", at(1, 22), at(2, 6), "draft"),
    # 带教资格剧本专用：陈岸周五 14-22 后厨班（同刻资格激活/代班主角；
    # 陈岸是苗芽的模块导师，仅作为班次原责任人发起代班，不担任该模块考官）；
    # 新学员苗芽被预先排入下一周一周一后厨班（标准升级后长期显示资格待核）
    ("sh-fri-kit-chen", "W1-FRI-K2-CHEN", "emp-chen", "post-kitchen", at(4, 14), at(4, 22), "published"),
    ("sh-w2-mon-k-miao", "W2-MON-K-MIAO", "emp-miao", "post-kitchen", at(7, 9), at(7, 17), "published"),
]

SEED_CLOCK_MIN = at(0, 8, 0)  # 周一 08:00


def seed_all(conn: sqlite3.Connection) -> None:
    """向已建表的空库写入种子数据。调用方负责事务提交。"""
    # 哈希串自包含盐与迭代参数，登录校验直接解析
    pw_hash = hash_password(DEMO_PASSWORD)
    salt = pw_hash.split("$")[2]
    for emp_id, no, name, role in EMPLOYEES:
        conn.execute(
            "INSERT INTO employees(id, employee_no, name, role, password_hash, password_salt) "
            "VALUES(?,?,?,?,?,?)",
            (emp_id, no, name, role, pw_hash, salt),
        )
    conn.execute("INSERT INTO stores(id,name,code,address,note) VALUES(?,?,?,?,?)", STORE)
    for pid, sid, code, name in POSTS:
        conn.execute("INSERT INTO posts(id,store_id,code,name) VALUES(?,?,?,?)", (pid, sid, code, name))
    for i, (eid, pid, vf, vt, note) in enumerate(SKILLS):
        conn.execute(
            "INSERT INTO skills(id,employee_id,post_id,valid_from_min,valid_to_min,note,created_clock_min) "
            "VALUES(?,?,?,?,?,?,?)",
            (f"sk-{i+1:02d}", eid, pid, vf, vt, note, 0),
        )
    for sid, code, eid, pid, s, e, status in SHIFTS:
        conn.execute(
            "INSERT INTO shifts(id,code,store_id,post_id,assignee_id,start_min,end_min,status,"
            "version,created_clock_min,updated_clock_min) VALUES(?,?,?,?,?,?,?,?,1,?,?)",
            (sid, code, STORE[0], pid, eid, s, e, status, 0, SEED_CLOCK_MIN),
        )
        if status == "published":
            h = scope_hash(STORE[0], pid, s, e)
            conn.execute(
                "INSERT INTO responsibilities(shift_id,store_id,post_id,assignee_id,start_min,end_min,"
                "source,source_ref,published_clock_min) VALUES(?,?,?,?,?,?, 'seed_publish','seed',?)",
                (sid, STORE[0], pid, eid, s, e, at(0, 7)),
            )
            conn.execute(
                "INSERT INTO commitments(id,shift_id,employee_id,scope_hash,status,source,"
                "confirmed_clock_min) VALUES(?,?,?,?, 'confirmed','manual',?)",
                (f"cmt-{sid}", sid, eid, h, at(0, 7)),
            )
            conn.execute(
                "INSERT INTO assignment_history(id,shift_id,employee_id,old_employee_id,change_type,"
                "ref_type,ref_id,operation_id,clock_min,note) VALUES(?, ?, ?, NULL, 'initial_publish',"
                "'seed','seed','op-seed', ?, '周表首次发布，员工已确认具体岗位时段')",
                (new_id("his-"), sid, eid, at(0, 7)),
            )
    conn.execute("INSERT INTO clock_state(id,now_min) VALUES(1,?)", (SEED_CLOCK_MIN,))
    conn.execute(
        "INSERT INTO audit_events(id,operation_id,clock_min,actor_id,actor_name,type,message,payload_json) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (new_id("ev-"), "op-seed", SEED_CLOCK_MIN, "emp-lin", "林知夏", "system.seed",
         "虚构门店星桥社区店首周班表与人员技能已初始化（演示数据）", "{}"),
    )
    seed_training_baseline(conn)


def seed_training_baseline(conn: sqlite3.Connection) -> None:
    """岗位带教基线：后厨岗 v1 适用标准（3 模块 + 虚构设备文本步骤）、
    三名考官的资格、两名学员的报名。学习/考核/资格证据由培训演示剧本或验证脚本产生。"""
    std_id = "std-post-kitchen-v1"
    conn.execute(
        "INSERT INTO training_standards(id,post_id,code,version,status,title,change_note,"
        "published_by,created_clock_min,published_clock_min) VALUES(?,?,?,1,'active',?,?,?,?,?)",
        (std_id, "post-kitchen", "KITCHEN-STD",
         "后厨岗位实操标准 v1（设备开机点检 / 投料温控 / 停机清洁收尾）",
         "首版三模块，配套虚构设备 XQ-DEV-07 蒸烤一体机文本操作步骤与观察判定条件",
         "emp-gu", 0, at(0, 7)),
    )
    for mi, m in enumerate(V1_MODULES, start=1):
        mid = f"tm-kitchen-v1-{m['module_key'].lower()}"
        conn.execute(
            "INSERT INTO training_modules(id,standard_id,module_key,seq,code,title,learn_minutes,"
            "exam_minutes,is_new_in_version) VALUES(?,?,?,?,?,?,?,?,0)",
            (mid, std_id, m["module_key"], mi, m["code"], m["title"],
             m["learn_minutes"], m["exam_minutes"]),
        )
        for st in m["steps"]:
            conn.execute(
                "INSERT INTO training_steps(id,module_id,seq,instruction,observation,criterion,critical) "
                "VALUES(?,?,?,?,?,?,?)",
                (f"ts-v1-{m['module_key'].lower()}-{st['seq']}", mid, st["seq"],
                 st["instruction"], st["observation"], st["criterion"],
                 1 if st.get("critical") else 0),
            )
    # 考官资格：均覆盖后厨岗位全部标准版本、演示周长期有效（考核时段由约考时逐场校验）
    for qid, examiner, note in (
        ("eq-zheng-kitchen", "emp-zheng", "考官郑直：后厨模块独立考核（第3日签署事后被确认当日资格无效）"),
        ("eq-yan-kitchen", "emp-yan", "考官严谨：后厨模块独立考核，承担补考与新标准模块"),
        ("eq-chen-kitchen", "emp-chen", "现场负责人陈岸同时具备考官资格；但担任某模块导师时不得考核同一模块"),
    ):
        conn.execute(
            "INSERT INTO examiner_qualifications(id,employee_id,post_id,standard_id,valid_from_min,"
            "valid_to_min,status,invalid_reason,invalidated_by,invalidated_clock_min,note,created_clock_min) "
            "VALUES(?,?, 'post-kitchen',NULL,0,NULL,'active','',NULL,NULL,?,0)",
            (qid, examiner, note),
        )
    # 学员报名：苗芽（主线三模块样例）、童同（多标准混合证据）
    for eid, note in (
        ("emp-miao", "新人苗芽：按分模块随学随考路线完成后厨资格"),
        ("emp-tong", "学员童同：其证据将跨 v1/v2 不同标准混合"),
    ):
        conn.execute(
            "INSERT INTO training_enrollments(id,employee_id,post_id,status,enrolled_by,"
            "enrolled_clock_min,note) VALUES(?,?, 'post-kitchen','active','emp-gu',?,?)",
            (f"en-{eid[-3:]}", eid, at(0, 7), note),
        )
    conn.execute(
        "INSERT INTO audit_events(id,operation_id,clock_min,actor_id,actor_name,type,message,payload_json) "
        "VALUES(?,?,?,?,?,?,?,?)",
        (new_id("ev-"), "op-seed-training", at(0, 7), "emp-gu", "顾培", "training.seed",
         "培训负责人顾培发布后厨 v1 标准（3 模块/9 观察步骤），登记 3 名考官资格与 2 名学员报名",
         '{"standard":"std-post-kitchen-v1","modules":3,"examiners":3,"enrollments":2}'),
    )
