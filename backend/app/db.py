"""SQLite 数据访问层：schema 初始化、连接管理、密码哈希。

数据库保存：人员与技能、门店岗位、排班工作表与已发布责任快照、
员工承诺、换班申请与逐人同意、责任变更历史、现场交接、审计事件、公司时钟与会话。
"""
from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("SCHED_DATA_DIR", str(BASE_DIR / "data")))
DB_PATH = Path(os.environ.get("SCHED_DB_PATH", str(DATA_DIR / "app.db")))

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS employees (
    id TEXT PRIMARY KEY,
    employee_no TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('scheduler','supervisor','lead','trainer','employee')),
    password_hash TEXT NOT NULL,
    password_salt TEXT NOT NULL,
    active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS stores (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    code TEXT UNIQUE NOT NULL,
    address TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS posts (
    id TEXT PRIMARY KEY,
    store_id TEXT NOT NULL REFERENCES stores(id),
    code TEXT NOT NULL,
    name TEXT NOT NULL,
    UNIQUE(store_id, code)
);

CREATE TABLE IF NOT EXISTS skills (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    valid_from_min INTEGER NOT NULL,
    valid_to_min INTEGER,
    note TEXT NOT NULL DEFAULT '',
    created_clock_min INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS shifts (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    store_id TEXT NOT NULL REFERENCES stores(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    assignee_id TEXT NOT NULL REFERENCES employees(id),
    start_min INTEGER NOT NULL,
    end_min INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','published')),
    version INTEGER NOT NULL DEFAULT 1,
    created_clock_min INTEGER NOT NULL,
    updated_clock_min INTEGER NOT NULL
);

-- 已发布责任快照：草稿编辑不改变这里；发布/换班生效时在同一事务内 upsert。
CREATE TABLE IF NOT EXISTS responsibilities (
    shift_id TEXT PRIMARY KEY REFERENCES shifts(id),
    store_id TEXT NOT NULL,
    post_id TEXT NOT NULL,
    assignee_id TEXT NOT NULL REFERENCES employees(id),
    start_min INTEGER NOT NULL,
    end_min INTEGER NOT NULL,
    source TEXT NOT NULL,
    source_ref TEXT,
    published_clock_min INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS commitments (
    id TEXT PRIMARY KEY,
    shift_id TEXT NOT NULL REFERENCES shifts(id),
    employee_id TEXT NOT NULL REFERENCES employees(id),
    scope_hash TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('confirmed','invalidated')),
    source TEXT NOT NULL DEFAULT 'manual',
    ref_request_id TEXT,
    confirmed_clock_min INTEGER NOT NULL,
    invalidated_clock_min INTEGER,
    UNIQUE(shift_id, employee_id)
);

CREATE TABLE IF NOT EXISTS swap_requests (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    kind TEXT NOT NULL CHECK(kind IN ('delegate','swap')),
    store_id TEXT NOT NULL REFERENCES stores(id),
    requester_id TEXT NOT NULL REFERENCES employees(id),
    orig_shift_id TEXT NOT NULL REFERENCES shifts(id),
    replacement_employee_id TEXT NOT NULL REFERENCES employees(id),
    reverse_shift_id TEXT REFERENCES shifts(id),
    status TEXT NOT NULL CHECK(status IN ('consulting','approved','rejected','cancelled')),
    title TEXT NOT NULL DEFAULT '',
    frozen_scope_json TEXT NOT NULL,
    lock_shift_ids_json TEXT NOT NULL,
    scope_dirty INTEGER NOT NULL DEFAULT 0,
    created_clock_min INTEGER NOT NULL,
    decided_clock_min INTEGER,
    approved_by TEXT REFERENCES employees(id),
    reject_reason TEXT,
    operation_id TEXT
);

CREATE TABLE IF NOT EXISTS swap_consents (
    id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL REFERENCES swap_requests(id) ON DELETE CASCADE,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    party_role TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','consented','withdrawn','stale')),
    scope_hash TEXT NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    created_clock_min INTEGER NOT NULL,
    decided_clock_min INTEGER,
    UNIQUE(request_id, employee_id)
);

CREATE TABLE IF NOT EXISTS assignment_history (
    id TEXT PRIMARY KEY,
    shift_id TEXT NOT NULL REFERENCES shifts(id),
    employee_id TEXT NOT NULL REFERENCES employees(id),
    old_employee_id TEXT REFERENCES employees(id),
    change_type TEXT NOT NULL,
    ref_type TEXT,
    ref_id TEXT,
    operation_id TEXT,
    clock_min INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS handovers (
    shift_id TEXT PRIMARY KEY REFERENCES shifts(id),
    incoming_employee_id TEXT NOT NULL REFERENCES employees(id),
    checked_in_clock_min INTEGER,
    checked_in_by TEXT REFERENCES employees(id),
    lead_confirmed_clock_min INTEGER,
    confirmed_by TEXT REFERENCES employees(id),
    status TEXT NOT NULL CHECK(status IN ('checked_in','completed'))
);

CREATE TABLE IF NOT EXISTS audit_events (
    id TEXT PRIMARY KEY,
    operation_id TEXT NOT NULL,
    clock_min INTEGER NOT NULL,
    actor_id TEXT,
    actor_name TEXT NOT NULL DEFAULT '',
    type TEXT NOT NULL,
    request_id TEXT,
    shift_id TEXT,
    message TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    created_clock_min INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS clock_state (
    id INTEGER PRIMARY KEY CHECK(id = 1),
    now_min INTEGER NOT NULL
);

-- ============================================================
-- 岗位带教与资格取得（题目新增领域；全部为虚构设备/流程）
-- 组织路线：分模块随学随考——每个必需模块学完即约考，证据逐模块积累；
-- 补考只针对明确失败/缺证范围，原通过记录永久保留。
-- ============================================================

-- 培训标准（版本化；同一岗位同一时刻只有一个 active，新版本发布即取代旧版本）
CREATE TABLE IF NOT EXISTS training_standards (
    id TEXT PRIMARY KEY,
    post_id TEXT NOT NULL REFERENCES posts(id),
    code TEXT NOT NULL,
    version INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','active','superseded')),
    title TEXT NOT NULL,
    change_note TEXT NOT NULL DEFAULT '',
    published_by TEXT REFERENCES employees(id),
    created_clock_min INTEGER NOT NULL,
    published_clock_min INTEGER,
    UNIQUE(post_id, version)
);

-- 标准下的必需模块；module_key 跨版本稳定，用于标准升级时的证据覆盖映射
CREATE TABLE IF NOT EXISTS training_modules (
    id TEXT PRIMARY KEY,
    standard_id TEXT NOT NULL REFERENCES training_standards(id),
    module_key TEXT NOT NULL,
    seq INTEGER NOT NULL,
    code TEXT NOT NULL,
    title TEXT NOT NULL,
    learn_minutes INTEGER NOT NULL DEFAULT 10,
    exam_minutes INTEGER NOT NULL DEFAULT 5,
    is_new_in_version INTEGER NOT NULL DEFAULT 0,
    UNIQUE(standard_id, module_key)
);

-- 虚构设备操作文本步骤 + 考官逐步骤观察判定点
CREATE TABLE IF NOT EXISTS training_steps (
    id TEXT PRIMARY KEY,
    module_id TEXT NOT NULL REFERENCES training_modules(id) ON DELETE CASCADE,
    seq INTEGER NOT NULL,
    instruction TEXT NOT NULL,
    observation TEXT NOT NULL,
    criterion TEXT NOT NULL,
    critical INTEGER NOT NULL DEFAULT 0
);

-- 标准升级时培训负责人的覆盖判定：新版本某必需模块能否由既有证据覆盖
CREATE TABLE IF NOT EXISTS standard_coverage (
    id TEXT PRIMARY KEY,
    new_standard_id TEXT NOT NULL REFERENCES training_standards(id),
    module_key TEXT NOT NULL,
    source_standard_id TEXT NOT NULL REFERENCES training_standards(id),
    source_module_key TEXT NOT NULL,
    covered INTEGER NOT NULL CHECK(covered IN (0,1)),
    rationale TEXT NOT NULL DEFAULT '',
    decided_by TEXT REFERENCES employees(id),
    decided_clock_min INTEGER NOT NULL,
    UNIQUE(new_standard_id, module_key)
);

-- 学员报名（员工-岗位；同一人同一岗位一条有效报名）
CREATE TABLE IF NOT EXISTS training_enrollments (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    status TEXT NOT NULL CHECK(status IN ('active','completed','closed')),
    enrolled_by TEXT REFERENCES employees(id),
    enrolled_clock_min INTEGER NOT NULL,
    note TEXT NOT NULL DEFAULT '',
    UNIQUE(employee_id, post_id)
);

-- 学习登记（初学/补学；导师只确认学习完成，不参与考核判定）
CREATE TABLE IF NOT EXISTS learning_records (
    id TEXT PRIMARY KEY,
    enrollment_id TEXT NOT NULL REFERENCES training_enrollments(id),
    employee_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    module_key TEXT NOT NULL,
    standard_id TEXT NOT NULL REFERENCES training_standards(id),
    kind TEXT NOT NULL CHECK(kind IN ('initial','remedial')),
    duration_minutes INTEGER NOT NULL DEFAULT 10,
    completed_clock_min INTEGER NOT NULL,
    mentor_id TEXT NOT NULL REFERENCES employees(id),
    status TEXT NOT NULL CHECK(status IN ('registered','confirmed')),
    mentor_confirmed_clock_min INTEGER,
    note TEXT NOT NULL DEFAULT '',
    created_clock_min INTEGER NOT NULL
);

-- 考官本人资格（须覆盖考核时段；与员工岗位技能是两套证据）
CREATE TABLE IF NOT EXISTS examiner_qualifications (
    id TEXT PRIMARY KEY,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    standard_id TEXT REFERENCES training_standards(id),
    valid_from_min INTEGER NOT NULL,
    valid_to_min INTEGER,
    status TEXT NOT NULL CHECK(status IN ('active','invalid')),
    invalid_reason TEXT NOT NULL DEFAULT '',
    invalidated_by TEXT REFERENCES employees(id),
    invalidated_clock_min INTEGER,
    note TEXT NOT NULL DEFAULT '',
    created_clock_min INTEGER NOT NULL
);

-- 考官“某日资格无效”的回溯确认（用于定位其当日已签结果，而非停账号）
CREATE TABLE IF NOT EXISTS examiner_invalidations (
    id TEXT PRIMARY KEY,
    examiner_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    day_index INTEGER NOT NULL,
    reason TEXT NOT NULL,
    recorded_by TEXT REFERENCES employees(id),
    recorded_clock_min INTEGER NOT NULL,
    UNIQUE(examiner_id, day_index)
);

-- 约考/考核场次：一个模块一次入场；补考=新场次；prep_minutes 为每次入场准备工时
CREATE TABLE IF NOT EXISTS exam_sessions (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    enrollment_id TEXT NOT NULL REFERENCES training_enrollments(id),
    employee_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    module_key TEXT NOT NULL,
    standard_id TEXT NOT NULL REFERENCES training_standards(id),
    module_id TEXT NOT NULL REFERENCES training_modules(id),
    attempt_no INTEGER NOT NULL DEFAULT 1,
    round_kind TEXT NOT NULL CHECK(round_kind IN ('first','retake')),
    examiner_id TEXT NOT NULL REFERENCES employees(id),
    scheduled_start_min INTEGER NOT NULL,
    exam_duration_min INTEGER NOT NULL DEFAULT 5,
    prep_minutes INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL CHECK(status IN ('scheduled','completed','cancelled')),
    created_by TEXT REFERENCES employees(id),
    created_clock_min INTEGER NOT NULL,
    result_clock_min INTEGER,
    verdict TEXT CHECK(verdict IN ('pass','return')),
    return_reason TEXT NOT NULL DEFAULT '',
    evidence_status TEXT NOT NULL DEFAULT 'valid'
        CHECK(evidence_status IN ('valid','under_review','voided')),
    review_id TEXT
);

-- 考官按文本步骤逐条记录的观察结果
CREATE TABLE IF NOT EXISTS exam_observations (
    id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES exam_sessions(id) ON DELETE CASCADE,
    step_id TEXT NOT NULL REFERENCES training_steps(id),
    result TEXT NOT NULL CHECK(result IN ('ok','issue')),
    note TEXT NOT NULL DEFAULT ''
);

-- 证据复核单（考官当日资格无效等触发；复核对象是其已签考核证据）
CREATE TABLE IF NOT EXISTS evidence_reviews (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    reason TEXT NOT NULL,
    triggered_by TEXT REFERENCES employees(id),
    triggered_clock_min INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('open','upheld','overturned')),
    resolution TEXT NOT NULL DEFAULT '',
    resolved_by TEXT REFERENCES employees(id),
    resolved_clock_min INTEGER
);

CREATE TABLE IF NOT EXISTS evidence_review_items (
    id TEXT PRIMARY KEY,
    review_id TEXT NOT NULL REFERENCES evidence_reviews(id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES exam_sessions(id),
    examiner_id TEXT NOT NULL REFERENCES employees(id),
    day_index INTEGER NOT NULL,
    prior_evidence_status TEXT NOT NULL
);

-- 岗位资格授予：全部必需模块在同一适用标准下有效通过后才生成；
-- evidence_json 记录每个模块引用的考核场次（真实证据链）。
CREATE TABLE IF NOT EXISTS qualifications (
    id TEXT PRIMARY KEY,
    code TEXT UNIQUE NOT NULL,
    employee_id TEXT NOT NULL REFERENCES employees(id),
    post_id TEXT NOT NULL REFERENCES posts(id),
    standard_id TEXT NOT NULL REFERENCES training_standards(id),
    status TEXT NOT NULL CHECK(status IN ('active','evidence_review','suspended','revoked')),
    activated_clock_min INTEGER NOT NULL,
    evidence_json TEXT NOT NULL DEFAULT '{}',
    review_id TEXT,
    note TEXT NOT NULL DEFAULT '',
    UNIQUE(employee_id, post_id, standard_id)
);

CREATE INDEX IF NOT EXISTS idx_tm_standard ON training_modules(standard_id);
CREATE INDEX IF NOT EXISTS idx_steps_module ON training_steps(module_id);
CREATE INDEX IF NOT EXISTS idx_learning_emp_module ON learning_records(employee_id, module_key);
CREATE INDEX IF NOT EXISTS idx_sessions_emp ON exam_sessions(employee_id);
CREATE INDEX IF NOT EXISTS idx_sessions_examiner ON exam_sessions(examiner_id);
CREATE INDEX IF NOT EXISTS idx_obs_session ON exam_observations(session_id);
CREATE INDEX IF NOT EXISTS idx_review_items_review ON evidence_review_items(review_id);
CREATE INDEX IF NOT EXISTS idx_qual_emp_post ON qualifications(employee_id, post_id);

CREATE INDEX IF NOT EXISTS idx_shifts_assignee_time ON shifts(assignee_id, start_min);
CREATE INDEX IF NOT EXISTS idx_resp_assignee_time ON responsibilities(assignee_id, start_min);
CREATE INDEX IF NOT EXISTS idx_consents_request ON swap_consents(request_id);
CREATE INDEX IF NOT EXISTS idx_audit_request ON audit_events(request_id);
CREATE INDEX IF NOT EXISTS idx_audit_shift ON audit_events(shift_id);
CREATE INDEX IF NOT EXISTS idx_hist_shift ON assignment_history(shift_id);
"""


def hash_password(password: str, salt: str | None = None) -> str:
    salt = salt or secrets.token_hex(16)
    iterations = 120_000
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), iterations)
    return f"pbkdf2${iterations}${salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        _, iterations_s, salt, expected = stored.split("$", 3)
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), int(iterations_s))
        return secrets.compare_digest(digest.hex(), expected)
    except Exception:
        return False


def new_id(prefix: str = "") -> str:
    return f"{prefix}{secrets.token_hex(8)}"


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def begin_immediate(conn: sqlite3.Connection) -> None:
    """进入立即写事务。

    Python sqlite3  legacy 隔离模式会在 DML 前隐式开事务；若同一连接此前已有
    未提交的简单写（例如演示剧本里先推进时钟），先落盘再开 IMMEDIATE，
    避免 “cannot start a transaction within a transaction”。
    """
    if conn.in_transaction:
        conn.commit()
    conn.execute("BEGIN IMMEDIATE")


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    """请求级连接；正常关闭。写事务由 service 层显式 BEGIN IMMEDIATE。"""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    conn.commit()


def reset_database() -> sqlite3.Connection:
    """删除并重建全部表（演示重置用）。"""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    tables = [
        "audit_events", "sessions", "clock_state", "handovers", "assignment_history",
        "swap_consents", "swap_requests", "commitments", "responsibilities", "shifts",
        "skills", "posts", "stores", "employees",
        "evidence_review_items", "evidence_reviews", "exam_observations", "exam_sessions",
        "examiner_invalidations", "examiner_qualifications", "learning_records",
        "training_enrollments", "standard_coverage", "training_steps", "training_modules",
        "training_standards", "qualifications",
    ]
    conn.execute("PRAGMA foreign_keys=OFF")
    for t in tables:
        conn.execute(f"DROP TABLE IF EXISTS {t}")
    conn.execute("PRAGMA foreign_keys=ON")
    init_schema(conn)
    return conn
