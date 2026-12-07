# 星桥门店 · 排班换班 + 岗位带教与资格取得应用

一个面向虚构门店的**排班 + 换班 + 现场接班 + 岗位带教/资格管理**全栈演示系统：

- **前端**：React 18 + TypeScript + Vite + React Router（总览、排班编辑、**岗位带教**、个人承诺、换班征询、主管审查、现场接班、办理追溯）。
- **后端**：FastAPI（Python 3.12）+ SQLite，业务规则全部在服务端用**整数分钟坐标**计算。
- **岗位带教与资格（本题新增）**：培训负责人版本化定义岗位标准/必需模块/虚构设备操作文本步骤与判定条件；学员报名、登记学习，导师只确认学习完成；独立考官逐步骤观察、逐模块判通过/退回；分模块随学随考、证据逐项积累、补考只处理失败范围；全部必需模块在**同一适用标准**下有效通过后岗位资格才激活，并直接作为排班/换班的资格闸门；标准升级覆盖判定、考官资格回溯复核、受影响未来班与替换/补考闭环全部可执行、可追溯。
- **交付**：根目录 `Dockerfile`（多阶段构建）+ `docker-compose.yml`，一条命令一键启动；本地开发方式见下。

> 题目中的工时/休息/技能/培训资格规则与设备（XQ-DEV-07 蒸烤一体机）均为**虚构教学规则/数据**，不是对真实劳动法规或行业认证的推断。门店、人员、班表、账号均为虚构数据。

---

## 1. 一键启动（Docker / Compose，推荐）

```bash
# 在仓库根目录 /workspace/164-feature-2 下
docker compose up --build
# 首次构建约几分钟（前端 npm 构建 + Python 依赖）
```

启动后：

- 应用（页面 + API 同源）：<http://localhost:8000>
- FastAPI 自带 Swagger / OpenAPI 文档：<http://localhost:8000/docs>
- 健康检查：<http://localhost:8000/api/health>

SQLite 数据保存在 Compose 命名卷 `xingqiao_sched_data`（容器内 `/data/app.db`），首次启动自动建表并写入种子数据（含培训基线）。

```bash
docker compose logs -f xingqiao-sched   # 看日志
docker compose down                     # 停止
docker compose down -v                  # 停止并删除数据卷（下次启动重新种子）
```

> 本隔离开发容器内没有 Docker 守护进程，因此镜像构建未在本环境实跑；已用等价的本地方式验证（后端 venv 直接 uvicorn + 前端 `npm run build` 由 FastAPI 同源托管，见第 4 节）。Dockerfile 依赖清单未新增任何包。

---

## 2. 本地开发启动

环境已预装：Python 3.12.10（`/opt/python-3.12/bin/python3`）、Node 22.14.0 / npm 10.9.2（`/opt/node-22/bin/node`）。
pip 源为清华镜像、npm 源为 npmmirror（`frontend/.npmrc`）。

### 2.1 后端（FastAPI + SQLite）

```bash
cd backend
/opt/python-3.12/bin/python3 -m venv .venv
.venv/bin/pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple
.venv/bin/uvicorn app.main:app --port 8000
# 开发热重载： .venv/bin/uvicorn app.main:app --reload --port 8000
```

本工作区已建好 `backend/.venv` 并装齐依赖，可直接：

```bash
cd /workspace/164-feature-2/backend
.venv/bin/uvicorn app.main:app --port 8000
```

后端启动时若库为空会自动建表 + 种子：1 个虚构门店、4 个岗位、**16 个账号**、26 条旧技能记录、28 个班次，
以及培训基线（后厨 v1 标准：3 模块 / 9 个文本观察步骤、3 名考官资格、2 名学员报名）。
数据库默认 `backend/data/app.db`，可用环境变量 `SCHED_DB_PATH` / `SCHED_DATA_DIR` 覆盖。

> 若本机 npm 因 `~/.npm` 权限报错，可加 `--cache /tmp/npm-cache` 重装前端依赖。

### 2.2 前端（React + TS）

方式 A —— 开发服务器（热更新，`/api` 代理到 `127.0.0.1:8000`）：

```bash
cd frontend
/opt/node-22/bin/npm install
/opt/node-22/bin/npm run dev          # http://localhost:5173
```

方式 B —— 构建后由 FastAPI 同源托管（与 Docker 形态一致）：

```bash
cd frontend
/opt/node-22/bin/npm run build        # 产物在 frontend/dist
cd ../backend && .venv/bin/uvicorn app.main:app --port 8000
# 直接访问 http://localhost:8000 即得到完整页面（含 /training 岗位带教页）
```

类型检查：`npm run typecheck`（`tsc --noEmit`）；生产构建：`npm run build`。

---

## 3. 测试账号（密码统一为 `demo1234`）

登录页可点击账号芯片一键登录。

| 工号 | 姓名 | 角色 | 用途 |
| --- | --- | --- | --- |
| `S001` | 林知夏 | 排班员 scheduler | 编周表、改班次、发布、登记技能、推进/设置公司时钟、重置与加载排班剧本 |
| `S002` | 周砚 | 主管 supervisor | 审查/批准换班、批准培训待核班的替换代班、复核结案 |
| `S003` | 陈岸 | 现场负责人 lead | 确认实际交接；**同时是苗芽/童同的模块导师**（不可考核本人带教模块），并持有考官资格 |
| `S004` | 顾培 | **培训负责人 trainer** | 定义/发布标准版本、逐条覆盖判定、登记考官资格与当日无效、开立/复核证据、加载培训演示剧本 |
| `S101` | 沈一（A） | 员工 | 周一与 B 互换、周五与 C 互换主角 |
| `S102` | 韩二（B） | 员工 | 周一 A/B 等长互换对手 |
| `S103` | 楚三（C） | 员工 | 周五 A/C 等长互换对手 |
| `S104` | 孟四（D） | 员工 | 跨午夜夜班、10h 休息边界、单向代班接人 |
| `S105` | 许五（E） | 员工 | 跨公司周工时拆分（周 0 恰好 40h） |
| `S106` | 赵六（F） | 员工 | 岗位技能班中到期草稿、代班场景 |
| `S107` | 钱七（G·备用） | 备用员工 | 并发竞争接人；**培训 v2 缺项后接替苗芽周五班的替换人** |
| `S108` | 孙八（H·备用） | 备用员工 | 确定性撤回/关闭与旧页回写场景 |
| `S109` | 郑直 | **独立考官** | 苗芽 KM-01/KM-02 首考/KM-03 签署；其第 3 日资格事后被确认无效，EX-005/EX-003 进复核 |
| `S110` | 严谨 | **独立考官** | 苗芽 KM-02 补学后复考（补考中改考官）、童同 v2 KM-03、苗芽 KM-03 重考与 KM-04 主考 |
| `S111` | 苗芽（新学员） | 员工 | **培训主线**：三模块各学 10 分钟、第 1/2/3 日学完；KM-02 首考失败、第 4 日补学复考；v1 资格 4925 激活与换班批准同刻；v2 新增 KM-04 后补模块、证据复核后重考，最终 v2 资格激活 |
| `S112` | 童同（学员） | 员工 | **多标准混合**：KM-01/02 通过于 v1、KM-03 通过于 v2，缺 KM-04，不自动获资格 |

---

## 4. 自动化验证方式与实际结论

先启动后端（本地 8000 或 Docker 映射的 8000），然后在仓库根目录：

```bash
./scripts/verify.sh
# 或分别运行：
/opt/python-3.12/bin/python3 scripts/verify_e2e.py            # 排班/换班/现场（118 项断言）
/opt/python-3.12/bin/python3 scripts/verify_training_e2e.py    # 岗位带教与资格（84 项断言）
# 自定义地址： BASE=http://127.0.0.1:8000 /opt/python-3.12/bin/python3 scripts/verify_training_e2e.py
```

`scripts/verify.sh` 会依次运行两套纯标准库脚本；两个脚本开头都会调用 `POST /api/demo/reset`
重置为种子数据，互不依赖执行顺序。

### 4.1 排班与换班回归（`scripts/verify_e2e.py`，11 节）

覆盖种子规则（跨午夜 10h 边界、跨周 40h 拆分、F 技能班中到期）、临时违规拦截、
R1 两日征询与争抢 409、R2 窄范围锁先行批准、44h 变体与旧同意失效、单向代班技能终判、
批准/撤回同刻 4 轮并发、旧页回写 409、现场签到双确认、追溯链与仪表盘，结尾加载排班剧本。

**本次实际执行结果（本环境，后端 `http://127.0.0.1:8000`，含全部培训改动）：`PASS=118  FAIL=0`，退出码 0。**

### 4.2 岗位带教与资格专项（`scripts/verify_training_e2e.py`，9 节，84 项断言）

全部经真实 HTTP 接口驱动（公司时钟用整数分钟推进）：

- **A 计划基线与工时口径**：v1 三模块/每模块 3 个文本步骤（含关键项）、3 名考官资格、2 名报名；
  工时对比 `分模块 3 次入场 = 3×(5 考核+5 准备)=30 分钟`、`统一一次 = 5+3×5=20 分钟`；员工发布标准 403。
- **B KM-01 全链路与分权**：学员登记学习→学员自确认 403→导师陈岸确认；无资格考官（苗芽）约考 422
  `EXAMINER_NOT_QUALIFIED`；导师=考官同人约考 409 `MENTOR_EXAMINER_CONFLICT`；郑直通过；
  **重复签通过幂等**（同场次第二次提交 `idempotent=true`，不产生第二条证据）；非指定考官录入 403。
- **C KM-02 首考失败**：「有 issue 却判通过」被 422 `PASS_HAS_ISSUES` 拒绝；据实退回并保留步骤级 issue。
- **D 证据积累与同刻激活**：KM-03 通过后 M1/M3 有效、M2 失败、不激活；第 4 日 KM-02 **补学**并**改由严谨复考**
  （EX-004，attempt_no=2）→ v1 资格 `QF-S111-KITCHEN-V1` 在坐标 **4925（周四 10:05）激活**；
  同一时钟分钟内陈岸→苗芽的周五班 `SW-001` 经苗芽同意、周砚批准生效，`decided_clock_min == activated_clock_min == 4925`。
- **E 标准升级与覆盖**：`upgrade-safety` 发布 v2（新增 KM-04 急停与燃气双确认，4 模块）；顾培逐条声明
  KM-01~03 既有证据覆盖、KM-04 不覆盖（含理由）；苗芽按 v2 计算仅缺 KM-04；`W1-FRI-K2-CHEN` 与
  `W2-MON-K-MIAO` 两个已发布未来班进入受影响清单。
- **F 主管安排替换**：苗芽→钱七（有后厨技能、无培训足迹）的周五班 `SW-002` 批准后移出待核；
  班次仍为已发布、责任人变 G，未删除任何值班；W2 班仍待核。
- **G 考官资格回溯无效**：登记郑直第 3 日（day_index=2）无效 → 开立 `RV-001`，**定位其当日签署的 EX-003**
  （苗芽 KM-03 通过）转 `under_review`；v1 资格转 `evidence_review`；郑直账号仍可 `/api/auth/me`；
  学习记录全部保留；W2 待核依据含 `review_keys=[KM-03]` 与 `missing_keys=[KM-04]`。
- **H 复核结案与补考闭环**：`overturn` 后 EX-003 标记 `voided`、v1 资格 `suspended`；
  苗芽仅对 KM-03（按 v2 模块、严谨重考）与 KM-04（学习+考核）补学补考 → 激活 `QF-S111-KITCHEN-V2`；
  W2 班移出受影响清单且 week=1 的 `issue_codes` 不再含 `QUALIFICATION_PENDING`；
  KM-02 首考退回 EX-002 与复考通过 EX-004 并存、KM-03 旧 voided 与 v2 新通过并存；
  实际 6 个入场场次/考官工时 60 分钟，郑直 3 场 30 分（含退回场）、严谨 3 场 30 分；审计链覆盖全部新事件类型。
- **I 一键剧本态**：`POST /api/training/showcase` 返回的时间线标记断言冲突拦截、重复幂等、同刻 4925、
  覆盖判定（KM-04=false）、童同 v1/v2 混合证据仍缺 KM-04、无效定位 EX-005→RV-001；
  终态 7 场次 / 1 开放复核 / 1 待核班 / 工时 70 分钟；剧本补发令牌可读取总览；审计链完整。

**本次实际执行结果：`PASS=84  FAIL=0`。** 经 `./scripts/verify.sh` 串联执行（生产形态服务器、前端已构建同源托管）：
`验证完成：PASS=118 FAIL=0` 与 `培训资格验证完成：PASS=84 FAIL=0`，`verify.sh` 退出码 0（合计 202 项断言）。

### 4.3 前端验证（实际执行）

- `npm run typecheck`（TypeScript 5.6 `--noEmit`）：**通过，0 错误**；
- `npm run build`（Vite 5）：**通过**，产物 `dist/assets/index-DiAWMwIf.js`（279.52 KB / gzip 89.22 KB）+
  `index-DEsM4suQ.css`（17.52 KB / gzip 4.57 KB）；
- 用 jsdom 24 加载**生产构建 bundle**、把 `fetch` 桥接到本机 FastAPI，模拟 **S004 顾培**登录并走查
  登录页 → 总览 → **岗位带教页**（工时 30/20 对比、v1/v2 标准与步骤、苗芽/童同、RV-001、W2 待核班、
  资格编码与复核徽章、观察明细弹窗）→ 排班页切「下一周」看到 W2-MON-K-MIAO 的 🎓 资格待核标记 →
  总览培训告警卡片：**UI_SMOKE PASS=23 FAIL=0，无致命 console 错误 / window error**。
- 后端以 uvicorn 实际运行，`/api/health`、`/`（SPA index）、`/assets/*.js`（200）与全部培训接口均经脚本/curl 实际调用。

---

## 5. 建议的手动剧本走查（UI）

### 5.1 排班换班主线（既有功能）

1. **S001 林知夏**登录 → 总览点 **「▶ 一键加载演示剧本」**：得到 R1（A/B 周一互换，征询中、跨越 2 个公司日）
   与 R2（A/C 周五互换，已批准生效）。
2. 换班征询页打开 `SW-001` 看范围指纹、窄范围锁、投影复核与时间线；可复现争抢 409、44h 拦截、旧同意 stale 等（见第 4.1 节）。
3. 顶部时钟控件可把公司时间设到任意「日期 + HH:MM」；现场接班、承诺确认、追溯页同理。

### 5.2 岗位带教与资格主线（本题新增，推荐按账号轮换）

1. **S004 顾培**登录 → 「岗位带教」→ 点 **「▶ 加载培训演示剧本」**：页面立即呈现编排好的完整终态
   （工时对比、v1/v2 标准、7 场考核、RV-001 复核、W2 待核班、童同混合标准）。
   剧本按钮会自动替换登录令牌，无需重新登录。
2. 想**亲手走一遍**：先在总览点「↺ 重置种子数据」（或调用 `POST /api/demo/reset`），然后：
   - **S111 苗芽**登录 → 岗位带教页点「＋ 登记学习」登记 KM-01（导师选陈岸）；
   - 退出换 **S003 陈岸** → 培训页顶部出现「待确认学习」→ 点「确认学习完成」（苗芽自己确认会被 403）；
   - 换 **S004 顾培** →「＋ 约考」KM-01、考官郑直、第 1 日 10:00；可故意选陈岸触发 **导师=考官 409**、选苗芽触发 **无考官资格 422**；
   - 顶部时钟设到第 1 日 10:05，换 **S109 郑直** → 场次行「录入判定」→ 逐步骤选合格、判通过；对同一场次重复提交可见幂等；
   - 按同样节奏完成 KM-02（第 2 日，郑直首考，把温控步骤记「不达标」并判退回）、KM-03（第 3 日，郑直通过）；
   - 第 4 日为 KM-02 登记**补学**、约考时**改选严谨**，10:05 录入通过 → 苗芽 v1 资格激活；
   - 时钟保持 10:05，换 **S003 陈岸** 在换班页对 `W1-FRI-K2-CHEN` 发起代班给苗芽，**S111** 同意、**S002 周砚**批准
     → 可在换班详情/审计看到批准与资格激活共享同一坐标 4925（同刻）。
3. **标准升级**：S004 在培训页点「发布 v2 安全确认标准」→ 弹窗中把 KM-01~03 判「可覆盖」、KM-04 判「不可覆盖」并填理由保存；
   培训页资格卡片立即显示苗芽 v2 仅缺 KM-04，受影响班出现周五班与 W2 周一班。
4. **安排替换**：在「受影响的已发布未来班」对周五班点「安排替换」→ 选钱七 → 创建代班 → 跳转换班详情，
   用 **S107 钱七**同意、**S002 周砚**批准；该班移出待核（W2 班仍待核）。
5. **考官回溯复核**：S004 在「证据复核」区对郑直第 3 日资格无效场景登记（剧本已自动生成 RV-001）；
   打开 RV-001 可看到被定位的 EX-003；点「⛔ 证据不予维持」结案 → 苗芽 v1 资格暂停。
6. **补考闭环**：S004 约考 KM-03（v2，考官严谨）与 KM-04（先登记学习、陈岸确认），
   换 **S110 严谨**分别录入通过 → 苗芽 **v2 资格激活**，W2 班待核解除、排班页下一周卡片的 🎓 标记消失。
7. 任意时刻在「资格详情」卡片查看每人「可做什么/尚缺什么/判定依据」——全部由真实学习、考核、覆盖与复核记录实时算出。

---

## 6. 关键设计与规则口径

### 6.1 时间坐标

- 所有班次/学习/考核时间在服务端保存为**整数分钟**：坐标 `t` = 自锚点 `2026-12-07（周一）00:00` 起的分钟数；
  每天 1440、公司周 10080，周序号 `t // 10080`。区间一律左闭右开 `[start, end)`。
- 培训样例坐标：第 1/2/3 日 = day 0/1/2（周一/二/三），第 4 日补学复考 = day 3（周四），
  标准升级/替换/复核 = day 4（周五），截止第 5 日（周五末坐标 8640）。

### 6.2 排班虚构规则（`backend/app/rules.py`）

1. **重叠** `OVERLAP`；2. **相邻休息 ≥ 10 小时** `REST_TOO_SHORT`；3. **公司周工时 ≤ 40h（2400 分钟，跨周按相交拆分）** `WEEK_HOURS_EXCEEDED`；
4. **旧岗位技能有效期覆盖整个班次时段** `SKILL_*`；
5. **岗位带教资格** `QUALIFICATION_PENDING`（新增，见 6.6）。

排班编辑页对全部工作表实时校验；换班预检/批准使用「已发布责任 + 本案相关草稿交换行」候选班表并叠加投影；
换班阻断口径：重叠/休息/工时/技能按受影响人收口，**资格问题按本案实际交换行收口**（当事人其他未来班的待核由培训流程另行处置，不阻止本次对另一班次的合法替换）。

### 6.3 换班保护协议、状态机与原子性

与基线一致：窄范围依赖锁定（交换行 + 投影后相邻休息依赖班）；`consulting → approved/rejected/cancelled`；
批准在 `BEGIN IMMEDIATE` 事务内过四道门禁并原子更换双方责任、写历史/承诺/审计，并发由 SQLite 写锁串行化。

### 6.4 现场接班与追溯

`handovers` 由员工签到 + 现场负责人双确认驱动；`audit_events`（append-only、`operation_id`、坐标、演员、类型、关联、JSON 载荷）
+ `assignment_history` + `commitments` + `handovers` 构成链路；前端「办理追溯」提供全局流与按班次/申请过滤。

### 6.5 数据与部署

SQLite（WAL、外键开）；请求级连接 + 服务层显式事务；启动空库自动种子；`/api/demo/reset` 与
`/api/training/showcase` 均重建全部表（清表清单已含全部培训表）。容器以单进程同时提供 `/api` 与 `frontend/dist` 静态产物（SPA 回退）。

### 6.6 岗位带教与资格口径（本题新增，`backend/app/training_service.py` + `routers/training.py`）

**考核组织路线（题目二选一，本系统采用「分模块随学随考」）**：每个必需模块学完即约考，证据逐模块积累；
样例三模块各学 10 分钟、分别第 1/2/3 日学完，每模块考核 5 分钟、考官每次入场准备 5 分钟、考官三日可用、截止第 5 日：
分模块三次入场共 **30 分钟**考官工时且第 1 日即知首项结果；统一第 3 日一次完整实操为 1 次入场、
`5 + 3×5 = 20 分钟`但首次结果最晚。系统在工时页用**真实场次记录**统计实际工时，并把两种路线作为规划对照
（`organization_compare`），明确「少一次入场只少一次准备工时，不减少任何必考模块」；**不实现第二套考核系统**。

**领域对象与状态**：

- `training_standards`（版本化，同岗位仅一个 `active`）→ `training_modules`（稳定 `module_key` 跨版本）→
  `training_steps`（虚构设备文本步骤 + 观察点 + 判定条件 + `critical`）；
- `standard_coverage`：升级时负责人对新版每个模块声明能否由旧标准证据覆盖（含理由、判定人、时间）；
- `training_enrollments`（报名）、`learning_records`（初学/补学；`registered → confirmed`，导师严格等于 `mentor_id`）；
- `examiner_qualifications`（考官资格，含有效期/标准范围）与 `examiner_invalidations`（某日资格无效回溯登记）；
- `exam_sessions`（一次模块入场 = 一场；首考/补考 `attempt_no`；考官、计划时刻、考核分钟、准备分钟；
  `scheduled → completed/cancelled`；结论 `pass/return`；证据状态 `valid/under_review/voided`）+
  `exam_observations`（逐步骤 `ok/issue`）；
- `evidence_reviews` + `evidence_review_items`（复核单与被定位场次）；
- `qualifications`（员工-岗位-标准版本唯一；`active/evidence_review/suspended/revoked`；`evidence_json` 记录每模块引用的场次证据）。

**关键不变量（服务端强制，e2e 逐条断言）**：

1. 约考前该模块必须已有**导师确认完成**的学习记录（`registered → confirmed`），否则 409 `LEARNING_NOT_CONFIRMED`；
   约考时考官资格必须覆盖考核时段（`valid_from <= start <= valid_to`、标准范围匹配），该日已被回溯无效则拒排；
2. 同一人是该模块学习记录的指定导师时，不能担任该场次考官（约考 409；判定录入还校验 Actor==场次考官，否则 403）；
3. 录入判定必须覆盖全部步骤；`pass` 不允许存在 `issue` 观察；`return` 必须有 issue 或退回原因；
   已完成场次的重复提交对**同一考官**幂等返回，不产生第二条证据（非考官在身份校验处即 403）；
4. 资格激活：对某标准逐模块计算，只有全部模块状态为 `passed`（有效通过证据，且经覆盖映射认可）才 upsert
   `qualifications=active`，激活时刻取判定提交的公司时钟；部分通过/退回/复核中/未学均不激活；
5. 补考只新增场次、只针对失败/作废/缺证模块；首考退回、旧通过、作废证据全部保留可查，不存在「重考一句抹去全部」；
6. 标准升级：现行标准切换为新版本后，旧资格记录保留为历史授予；新缺口由覆盖表 + 证据状态实时算出
   （未声明覆盖或来源证据失效都算缺/复核），生成需补模块；
7. 考官当日资格无效：按「签署/判定时刻落在该日」定位其**全部已签场次**转 `under_review`、开复核单、
   依赖证据的资格转 `evidence_review`，不能再用于新激活；员工学习事实与考官账号均保留；
   复核 `uphold` 恢复证据并在齐套时恢复资格，`overturn` 将证据置 `voided`、资格 `suspended`，须重考；
8. 排班闸门 `rules.QUALIFICATION_PENDING`：仅对已进入培训体系（有报名/场次/资格）的员工-岗位生效，
   并由培训资格层接管该键的岗位能力判定（旧技能规则不再重复）；未进入体系的老员工继续由技能有效期规则管辖，
   因此既有排班/换班 118 项断言不受影响。受影响未来班接口给出待核班次、原因键与可替换人选（现行培训资格或覆盖时段的旧技能）。

---

## 7. 目录结构

```
/workspace/164-feature-2
├── Dockerfile, docker-compose.yml, .dockerignore, .gitignore
├── README.md
├── scripts/
│   ├── verify.sh                 # 依次运行两套 e2e（PY=/opt/python-3.12/bin/python3 ./scripts/verify.sh）
│   ├── verify_e2e.py             # 排班/换班/现场 118 项断言（纯标准库）
│   └── verify_training_e2e.py    # 岗位带教与资格 84 项断言（纯标准库）
├── backend/
│   ├── requirements.txt          # fastapi / uvicorn / pydantic（无新增依赖）
│   └── app/
│       ├── main.py               # FastAPI 入口、CORS、静态托管、启动种子、路由注册
│       ├── db.py                 # SQLite schema（含 14 张培训表）/连接/密码哈希/重置清单
│       ├── timeutil.py           # 整数分钟坐标与格式化
│       ├── rules.py              # 排班规则引擎（含 QUALIFICATION_PENDING 资格闸门）
│       ├── training_service.py   # 培训领域：标准/步骤/覆盖/学习/约考/判定/资格计算/复核/工时/受影响班/一键剧本
│       ├── seed.py               # 虚构门店、班表、账号与培训基线（v1 标准/考官资格/报名）
│       ├── schemas.py            # Pydantic 模型（含全部培训请求体）
│       ├── serializers.py        # 行→API 字典、范围指纹
│       ├── deps.py               # 连接依赖、登录/角色校验（角色含 trainer）
│       ├── services.py           # 排班/承诺/换班状态机/现场/仪表盘（接入资格闸门与培训摘要）
│       └── routers/              # auth clock catalog schedule swaps site audit demo training
└── frontend/
    ├── package.json, vite.config.ts, tsconfig.json, .npmrc, index.html
    └── src/
        ├── main.tsx, App.tsx, api.ts, auth.tsx, format.ts, styles.css
        ├── components/            # Layout（导航含「岗位带教」）、common（Modal/Toast/useAsync…）
        └── pages/                 # Login Dashboard Schedule Training Commitments Swaps
                                   # SwapDetail Review Site Trace
```

培训页 `frontend/src/pages/Training.tsx` 为单页工作台，含：统计卡、工时与组织路线对比、
标准/模块/文本步骤与覆盖判定、学员学习与导师确认、考官场次与逐步骤判定弹窗、资格详情与依据、
受影响未来班与替换/补考入口、证据复核结论、报名/学习/约考/覆盖/替换/复核等弹窗；排班页班次卡与
总览告警卡均链接到该页。

---

## 8. 备注

- 数据库与账号仅供隔离开发/演示；`demo1234` 不是生产凭据。
- 容器内重跑验证：`docker compose exec xingqiao-sched python scripts/verify_e2e.py` 与
  `docker compose exec xingqiao-sched python scripts/verify_training_e2e.py`（容器内服务在 `127.0.0.1:8000`）。
- 本项目沿用题目基线的 SQLite 架构，未使用环境中预装的 PostgreSQL/Redis；培训功能同样只依赖 SQLite 与 Python 标准库。
- 所有培训/设备/资格规则均为题目虚构的教学规则，不代表真实劳动法规、设备规范或行业认证要求。
