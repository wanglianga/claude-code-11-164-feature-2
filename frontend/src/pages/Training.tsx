import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api, setSession } from '../api'
import { useAuth } from '../auth'
import { ErrorBox, Loading, Modal, StatusBadge, useAsync, useToast } from '../components/common'
import { dayLabel, fmtDuration, fmtHM, formTimeToMin } from '../format'

/* eslint-disable @typescript-eslint/no-explicit-any */
type Ov = any

const STAFF_ROLES = ['trainer', 'scheduler', 'supervisor']
const STANDARD_ADMIN = ['trainer', 'scheduler']

const MODULE_BADGE: Record<string, { cls: string; text: string }> = {
  passed: { cls: 'badge-green', text: '有效通过' },
  review: { cls: 'badge-amber', text: '证据复核中' },
  failed: { cls: 'badge-red', text: '退回·待补考' },
  scheduled: { cls: 'badge-blue', text: '已约考' },
  learned: { cls: 'badge-teal', text: '学完待考' },
  learning_registered: { cls: 'badge-gray', text: '学习待导师确认' },
  not_started: { cls: 'badge-gray', text: '未开始' },
}

const QUAL_BADGE: Record<string, { cls: string; text: string }> = {
  active: { cls: 'badge-green', text: '资格生效' },
  evidence_review: { cls: 'badge-amber', text: '证据复核·暂停' },
  suspended: { cls: 'badge-red', text: '已暂停（待补考）' },
  revoked: { cls: 'badge-red', text: '已撤销' },
}

const REVIEW_BADGE: Record<string, { cls: string; text: string }> = {
  open: { cls: 'badge-amber', text: '复核中' },
  upheld: { cls: 'badge-green', text: '维持有效' },
  overturned: { cls: 'badge-red', text: '证据作废' },
}

function ToneBadge({ tone, children }: { tone: string; children: React.ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>
}

function SectionHead({ id, title, sub, actions }: { id?: string; title: string; sub?: string; actions?: React.ReactNode }) {
  return (
    <div className="card-title" id={id} style={{ scrollMarginTop: 80 }}>
      <div>
        <h2>{title}</h2>
        {sub && <div className="small muted mt-8" style={{ maxWidth: 980 }}>{sub}</div>}
      </div>
      {actions && <div className="flex gap-8 wrap">{actions}</div>}
    </div>
  )
}

export default function TrainingPage() {
  const { employee, refreshMe } = useAuth()
  const toast = useToast()
  const nav = useNavigate()
  const q = useAsync<Ov>(() => api('GET', '/training/overview'), [])
  const [modal, setModal] = useState<any>(null)
  const [showBusy, setShowBusy] = useState(false)

  const me = employee
  const isStaff = !!me && STAFF_ROLES.includes(me.role)
  const isStandardAdmin = !!me && STANDARD_ADMIN.includes(me.role)

  async function loadShowcase() {
    setShowBusy(true)
    try {
      const r = await api<any>('POST', '/training/showcase', {})
      if (r.token) setSession(r.token, r.employee)
      await refreshMe()
      q.reload()
      const sm = (r.timeline || []).find((x: any) => x.step === 'same-moment-qualification-and-swap')
      toast(`培训演示剧本已加载：${r.counts.sessions} 场考核、${r.counts.affected_shifts} 个待核班、${r.counts.reviews_open} 个复核单`
        + (sm?.same_minute ? `；资格激活与换班批准同在坐标 ${sm.activation_min}` : ''), 'success')
    } catch (e: any) {
      toast(e?.detail?.message ?? e.message ?? '培训剧本加载失败', 'error')
    } finally {
      setShowBusy(false)
    }
  }

  if (q.loading) return <Loading text="加载培训计划、学习与资格记录…" />
  if (q.error || !q.data) return <ErrorBox error={q.error} onReload={q.reload} />
  const ov: Ov = q.data

  async function quickConfirm(lrId: string, label: string) {
    try {
      await api('POST', `/training/learning/${lrId}/confirm`, { note: '导师在培训页确认学习完成' })
      toast(`已确认：${label} 的学习完成（仅学习事实，不含考核判定）`, 'success')
      q.reload()
    } catch (e: any) {
      toast(e?.detail?.message ?? e.message ?? '确认失败', 'error')
    }
  }

  return (
    <div>
      <div className="page-head">
        <div>
          <h1>岗位带教与资格取得</h1>
          <div className="sub">
            新人签到不等于能顶岗：培训负责人定义岗位模块、虚构设备操作文本步骤与判定条件；学员报名并登记学习，
            导师只确认学习完成；独立考官逐模块观察判定。<b>本系统采用「分模块随学随考」</b>——证据逐项积累、
            补考只处理失败/缺证范围；全部必需模块在同一适用标准下有效通过，岗位资格才激活，排班引用真实资格。
          </div>
        </div>
        <div className="actions">
          <button className="btn btn-ghost" onClick={q.reload}>↻ 刷新记录</button>
          {isStaff && (
            <button className="btn btn-primary" disabled={showBusy} onClick={loadShowcase}>
              {showBusy ? '编排中…' : '▶ 加载培训演示剧本'}
            </button>
          )}
        </div>
      </div>

      {!isStaff && (
        <div className="alert alert-info">
          当前以 <b>{me?.name}（{me?.employee_no}）</b> 身份查看。学员可登记本人学习；只有被指定为某模块导师的账号能确认学习，
          只有场次指定考官能录入判定；标准发布/覆盖判定/复核由培训负责人（S004 顾培）等管理角色操作。
        </div>
      )}

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <div className="card stat accent-brand"><span className="num">{ov.counts.standards}</span><span className="label">培训标准版本（现行 v{ov.standards.filter((s: any) => s.status === 'active').map((s: any) => s.version).join('/') || '—'}）</span></div>
        <div className="card stat accent-teal"><span className="num">{ov.counts.enrollments}</span><span className="label">在训报名（学员-岗位）</span></div>
        <div className="card stat accent-green"><span className="num">{ov.counts.qualifications_active}</span><span className="label">当前生效岗位资格</span></div>
        <div className="card stat accent-red"><span className="num">{ov.counts.affected_shifts}</span><span className="label">资格待核未来班 · 复核 {ov.counts.reviews_open}</span></div>
      </div>

      <WorkloadCard ov={ov} />

      <PlanCard ov={ov} isStandardAdmin={isStandardAdmin} onUpgrade={async () => {
        if (!window.confirm('发布后厨岗位标准 v2：在 v1 三模块基础上新增「KM-04 急停与燃气双确认」？\n发布后须由培训负责人逐条声明既有证据覆盖情况。')) return
        try {
          const r = await api<any>('POST', '/training/standards/upgrade-safety', {})
          toast('v2 标准已发布，旧版本转为历史标准；请逐条登记覆盖判定', 'success')
          q.reload()
          setModal({ kind: 'coverage', standard: r.standard })
        } catch (e: any) { toast(e?.detail?.message ?? e.message ?? '发布失败', 'error') }
      }} onCoverage={(s: any) => setModal({ kind: 'coverage', standard: s })} onEnroll={() => setModal({ kind: 'enroll' })} canEnroll={isStaff} />

      <LearningCard ov={ov} meId={me?.id} onLearn={(enr: any, key?: string) => setModal({ kind: 'learn', enrollment: enr, moduleKey: key })} onConfirm={quickConfirm} />

      <SessionsCard ov={ov} meId={me?.id} isStaff={isStaff}
        onSchedule={(preset?: any) => setModal({ kind: 'schedule', preset })}
        onResult={(s: any) => setModal({ kind: 'result', session: s })}
        onView={(s: any) => setModal({ kind: 'session', session: s })} />

      <QualificationsCard ov={ov} />

      <AffectedCard ov={ov} onReplace={(s: any) => setModal({ kind: 'replace', shift: s })}
        onMakeup={(s: any) => setModal({ kind: 'schedule', preset: { employee_id: s.assignee_id, post_id: s.post_id, moduleKey: (s.gate.review_keys[0] || s.gate.missing_keys[0] || '') } })} />

      <ReviewsCard ov={ov} isStaff={isStaff} onResolve={(r: any) => setModal({ kind: 'review', review: r })} />

      <footer className="small muted-3" style={{ padding: '8px 4px 0' }}>
        全部培训数据为题目虚构：设备 XQ-DEV-07 蒸烤一体机、操作步骤与判定条件均为教学文本，不涉及真实设备或行业认证。
        时间坐标与排班系统一致（锚点 2026-12-07 周一 00:00 = 0 分钟）。
      </footer>

      {modal?.kind === 'enroll' && <EnrollModal ov={ov} onClose={() => setModal(null)} onSaved={() => { setModal(null); q.reload() }} />}
      {modal?.kind === 'learn' && <LearnModal ov={ov} preset={modal} onClose={() => setModal(null)} onSaved={() => { setModal(null); q.reload() }} />}
      {modal?.kind === 'schedule' && <ScheduleModal ov={ov} preset={modal.preset} onClose={() => setModal(null)} onSaved={() => { setModal(null); q.reload() }} />}
      {modal?.kind === 'result' && <ResultModal session={modal.session} ov={ov} onClose={() => setModal(null)} onSaved={() => { setModal(null); q.reload() }} />}
      {modal?.kind === 'session' && <SessionDetailModal session={modal.session} ov={ov} onClose={() => setModal(null)} />}
      {modal?.kind === 'coverage' && <CoverageModal standard={modal.standard} onClose={() => setModal(null)} onSaved={() => { setModal(null); q.reload() }} />}
      {modal?.kind === 'replace' && <ReplaceModal shift={modal.shift} ov={ov} onClose={() => setModal(null)} onNav={nav} onSaved={() => { setModal(null); q.reload() }} />}
      {modal?.kind === 'review' && <ReviewModal review={modal.review} onClose={() => setModal(null)} onSaved={() => { setModal(null); q.reload() }} />}
    </div>
  )
}

// ---------------------------------------------------------------- 工时与组织路线
function WorkloadCard({ ov }: { ov: Ov }) {
  const w = ov.workload
  const cmp = w.organization_compare
  return (
    <div className="card mb-16">
      <SectionHead title="考核组织方式与考官工时（实际排课记录统计）"
        sub="本系统选择「分模块随学随考」：模块学完即约考，首项结果在第 1 日即可知，证据逐项积累、可拼零散考官时段；代价是多次入场与交接。下方对比统一一次完整实操的工时与反馈时机——少一次入场只少一次准备工时，绝不减少必考模块。" />
      <div className="grid grid-2" style={{ marginBottom: 12 }}>
        <div className="tr-route tr-route-chosen">
          <div className="flex-between">
            <b>✅ 采用：分模块随学随考（样例三模块）</b>
            <ToneBadge tone="green">{cmp?.module_route.total_minutes} 分钟考官工时</ToneBadge>
          </div>
          <div className="small mt-8">入场 {cmp?.module_route.entries} 次 ×（考核 {cmp?.exam_each_minutes} 分 + 准备 {cmp?.entry_prep_minutes} 分）=
            考核 {cmp?.module_route.exam_minutes} + 准备 {cmp?.module_route.prep_minutes} = <b>{cmp?.module_route.total_minutes} 分钟</b></div>
          <div className="small muted mt-8">反馈时机：{cmp?.module_route.first_result}；{cmp?.module_route.tradeoff}</div>
        </div>
        <div className="tr-route">
          <div className="flex-between">
            <b>对照：全部学完后一次完整岗位实操</b>
            <ToneBadge tone="gray">{cmp?.unified_route.total_minutes} 分钟考官工时</ToneBadge>
          </div>
          <div className="small mt-8">入场 {cmp?.unified_route.entries} 次 × 准备 {cmp?.entry_prep_minutes} 分 + 考核合计 {cmp?.unified_route.exam_minutes} 分
            = <b>{cmp?.unified_route.total_minutes} 分钟</b></div>
          <div className="small muted mt-8">反馈时机：{cmp?.unified_route.first_result}；{cmp?.unified_route.tradeoff}</div>
        </div>
      </div>
      <div className="table-wrap">
        <table className="tbl">
          <thead><tr><th>考官</th><th>入场场次</th><th>考核分钟</th><th>入场准备</th><th>工时合计</th><th>通过/退回</th><th>按日分布</th></tr></thead>
          <tbody>
            {w.by_examiner.map((x: any) => (
              <tr key={x.examiner_id}>
                <td><b>{x.examiner_name}</b> <span className="muted small">{x.examiner_id}</span></td>
                <td className="mono">{x.entries}</td>
                <td className="mono">{x.exam_minutes}</td>
                <td className="mono">{x.prep_minutes}</td>
                <td className="mono"><b>{x.total_minutes} 分</b></td>
                <td><ToneBadge tone="green">{x.pass} 通过</ToneBadge> <ToneBadge tone="red">{x.return} 退回</ToneBadge></td>
                <td className="small">{w.by_day.filter((d: any) => w.entries.some((e: any) => e.examiner_id === x.examiner_id && e.day_index === d.day_index))
                  .map((d: any) => `第${d.day_index + 1}日 ${d.entries}场/${d.total_minutes}分`).join('；') || '—'}</td>
              </tr>
            ))}
            {w.by_examiner.length === 0 && <tr><td colSpan={7} className="empty">尚未安排考核场次</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="small muted mt-8">
        实际已排 {w.total_entries} 个考核入场场次，考官工时合计 <b>{w.total_examiner_minutes}</b> 分钟
        （考核 {w.total_exam_minutes} + 每次入场准备 {w.total_prep_minutes}）；补考/复考各为独立入场，如实计入。
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 培训计划 / 标准
function PlanCard({ ov, isStandardAdmin, onUpgrade, onCoverage, onEnroll, canEnroll }: {
  ov: Ov; isStandardAdmin: boolean; onUpgrade: () => void; onCoverage: (s: any) => void;
  onEnroll: () => void; canEnroll: boolean }) {
  return (
    <div className="card mb-16">
      <SectionHead title="培训计划 · 岗位标准、模块与判定条件"
        sub="标准按版本管理：同一岗位同时只有一个适用（active）版本；每个模块含虚构设备操作文本步骤、考官应观察的动作与合格判定条件。标准升级新增安全确认时，覆盖判定留痕，不能靠改模块标题让旧资格自动齐全。"
        actions={<>
          {canEnroll && <button className="btn btn-soft btn-sm" onClick={onEnroll}>＋ 学员报名</button>}
          {isStandardAdmin && <button className="btn btn-primary btn-sm" onClick={onUpgrade}>发布 v2 安全确认标准</button>}
        </>} />
      <div className="grid grid-2">
        {ov.standards.map((s: any) => (
          <div key={s.id} className={`tr-standard ${s.status === 'active' ? 'tr-standard-active' : ''}`}>
            <div className="flex-between wrap">
              <div>
                <b>{s.title}</b>
                <div className="small muted mt-8">{s.post_name} · {s.code} · 版本 v{s.version} · {s.published_text ?? '未发布'}</div>
              </div>
              <StatusBadge status={s.status === 'active' ? 'published' : 'draft'}
                label={s.status === 'active' ? '当前适用标准' : s.status === 'superseded' ? '历史标准（被取代）' : '草稿'} />
            </div>
            <div className="small mt-8" style={{ color: 'var(--ink-2)' }}>变更说明：{s.change_note || '—'}</div>
            <div className="tr-modules">
              {s.modules.map((m: any) => (
                <details key={m.id} className="tr-module">
                  <summary>
                    <span className="mono small">{m.code}</span>
                    <b style={{ marginLeft: 8 }}>{m.title}</b>
                    {m.is_new_in_version && <ToneBadge tone="violet">本版新增安全确认</ToneBadge>}
                    <span className="small muted" style={{ marginLeft: 'auto' }}>学 {m.learn_minutes} 分 · 考 {m.exam_minutes} 分 · {m.steps.length} 步骤</span>
                  </summary>
                  <ol className="tr-steps">
                    {m.steps.map((st: any) => (
                      <li key={st.id} className={st.critical ? 'tr-step-critical' : ''}>
                        <div><b>操作 {st.seq}：</b>{st.instruction}{st.critical && <ToneBadge tone="red">关键项</ToneBadge>}</div>
                        <div className="small muted">👁 观察：{st.observation}</div>
                        <div className="small"><b>判定：</b>{st.criterion}</div>
                      </li>
                    ))}
                  </ol>
                </details>
              ))}
            </div>
            {s.coverage.length > 0 && (
              <div className="mt-12">
                <div className="small" style={{ fontWeight: 650, marginBottom: 6 }}>负责人覆盖判定（{s.coverage.length} 项）</div>
                <table className="tbl tbl-compact">
                  <thead><tr><th>新版模块</th><th>是否覆盖</th><th>证据来源</th><th>说明 / 判定人</th></tr></thead>
                  <tbody>
                    {s.coverage.map((c: any) => (
                      <tr key={c.id}>
                        <td className="mono">{c.module_key}</td>
                        <td>{c.covered ? <ToneBadge tone="green">既有证据可覆盖</ToneBadge> : <ToneBadge tone="red">未覆盖·须补</ToneBadge>}</td>
                        <td className="small">v{c.source_standard_version} / {c.source_module_key}</td>
                        <td className="small">{c.rationale}<div className="muted">{c.decided_by_name} · {c.decided_text}</div></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {isStandardAdmin && s.status === 'active' && s.version >= 2 && (
              <div className="mt-12"><button className="btn btn-ghost btn-sm" onClick={() => onCoverage(s)}>✎ 登记/修改覆盖判定</button></div>
            )}
          </div>
        ))}
      </div>
      <ExaminerQuals ov={ov} />
    </div>
  )
}

function ExaminerQuals({ ov }: { ov: Ov }) {
  return (
    <details className="mt-12">
      <summary className="small" style={{ fontWeight: 650, cursor: 'pointer' }}>考官资格台账（{ov.examiner_qualifications.length} 条；约考时逐场校验覆盖考核时段）</summary>
      <div className="table-wrap mt-8">
        <table className="tbl">
          <thead><tr><th>考官</th><th>岗位</th><th>标准范围</th><th>有效期</th><th>状态</th><th>备注</th></tr></thead>
          <tbody>
            {ov.examiner_qualifications.map((q: any) => (
              <tr key={q.id}>
                <td><b>{q.employee_name}</b> <span className="muted small">{q.employee_no}</span></td>
                <td>{q.post_name}</td>
                <td>{q.standard_version ? `标准 v${q.standard_version}` : '该岗位全部标准版本'}</td>
                <td className="small nowrap">{q.valid_from_text} → {q.valid_to_text}</td>
                <td>{q.status === 'active' ? <ToneBadge tone="green">有效</ToneBadge> : <ToneBadge tone="red">无效</ToneBadge>}</td>
                <td className="small muted">{q.note}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {ov.examiner_invalidations?.length > 0 && (
        <div className="alert alert-warn mt-12 mb-0 small">
          回溯无效登记：{ov.examiner_invalidations.map((i: any) =>
            `${ov.employees.find((e: any) => e.id === i.examiner_id)?.name ?? i.examiner_id} 第${i.day_index + 1}日（${i.reason}）`).join('；')}
          —— 对应已签结果见「证据复核」。
        </div>
      )}
    </details>
  )
}

// ---------------------------------------------------------------- 学习与补学
function LearningCard({ ov, meId, onLearn, onConfirm }: {
  ov: Ov; meId?: string; onLearn: (enr: any, key?: string) => void; onConfirm: (lrId: string, label: string) => void }) {
  const allRecords = ov.enrollments.flatMap((e: any) =>
    (e.learning_records || []).map((lr: any) => ({ ...lr, enrollment: e })))
  const pendingMine = allRecords.filter((lr: any) => lr.status === 'registered' && lr.mentor_id === meId)
  return (
    <div className="card mb-16">
      <SectionHead title="学员报名 · 学习登记与导师确认（含补学）"
        sub="学员登记每个模块的学习（初学/补学，样例每模块 10 分钟）并指定导师；导师只能确认学习完成，不能判定实操。补学记录独立保留，补考不抹掉原通过。"
        actions={<button className="btn btn-soft btn-sm" onClick={() => onLearn(ov.enrollments[0])}>＋ 登记学习</button>} />
      {pendingMine.length > 0 && (
        <div className="alert alert-success">
          你是以下学习记录的指定导师，待确认：
          {pendingMine.map((lr: any) => (
            <span key={lr.id} className="flex gap-8" style={{ marginTop: 6 }}>
              <b>{lr.enrollment.employee_name} · {lr.module_code || lr.module_key}（{lr.kind === 'remedial' ? '补学' : '初学'}）</b>
              <button className="btn btn-green btn-xs" onClick={() => onConfirm(lr.id, `${lr.enrollment.employee_name} ${lr.module_key}`)}>✔ 确认学习完成</button>
            </span>
          ))}
        </div>
      )}
      <div className="grid grid-2">
        {ov.enrollments.map((e: any) => (
          <div key={e.id} className="tr-enroll">
            <div className="flex-between wrap">
              <div><b>{e.employee_name}</b> <span className="muted small">{e.employee_no}</span> · {e.post_name}</div>
              <ToneBadge tone={e.readiness?.ready ? 'green' : 'amber'}>
                {e.readiness?.ready ? `v${e.active_standard_version} 资格齐套` : `v${e.active_standard_version} 未齐（${e.readiness?.makeup_keys?.length ?? 0} 模块待办）`}
              </ToneBadge>
            </div>
            <div className="tr-module-progress">
              {e.readiness?.modules.map((m: any) => {
                const b = MODULE_BADGE[m.state] ?? { cls: 'badge-gray', text: m.state_label }
                return (
                  <div key={m.module_key} className="tr-mp-row">
                    <span className="mono small" style={{ width: 44 }}>{m.code}</span>
                    <span className="small" style={{ flex: 1 }}>{m.title}{m.is_new_in_version && <ToneBadge tone="violet">新</ToneBadge>}</span>
                    <span className={`badge ${b.cls}`}>{b.text}</span>
                    {m.evidence && <span className="small muted nowrap">{m.evidence.code}·{m.evidence.examiner_name}·v{m.evidence.standard_version}</span>}
                    {m.state !== 'passed' && (
                      <button className="btn btn-xs btn-ghost" onClick={() => onLearn(e, m.module_key)}>登记学习</button>
                    )}
                  </div>
                )
              })}
            </div>
            <details>
              <summary className="small muted" style={{ cursor: 'pointer', marginTop: 6 }}>学习记录（{e.learning_records.length} 条，含补学）</summary>
              <table className="tbl tbl-compact mt-8">
                <thead><tr><th>模块</th><th>类型</th><th>时长</th><th>学完时间</th><th>导师</th><th>确认</th></tr></thead>
                <tbody>
                  {e.learning_records.map((lr: any) => {
                    const mentor = ov.employees.find((x: any) => x.id === lr.mentor_id)
                    return (
                      <tr key={lr.id}>
                        <td className="mono">{lr.module_key}</td>
                        <td>{lr.kind === 'remedial' ? <ToneBadge tone="amber">补学</ToneBadge> : '初学'}</td>
                        <td className="mono">{lr.duration_minutes}分</td>
                        <td className="small nowrap">{lr.completed_text}</td>
                        <td className="small">{mentor?.name ?? lr.mentor_id}</td>
                        <td>{lr.status === 'confirmed'
                          ? <ToneBadge tone="green">已确认 {lr.mentor_confirmed_text?.split('（')[0]}</ToneBadge>
                          : lr.mentor_id === meId
                            ? <button className="btn btn-green btn-xs" onClick={() => onConfirm(lr.id, `${e.employee_name} ${lr.module_key}`)}>确认</button>
                            : <ToneBadge tone="gray">待导师确认</ToneBadge>}</td>
                      </tr>
                    )
                  })}
                  {e.learning_records.length === 0 && <tr><td colSpan={6} className="empty">尚无学习登记</td></tr>}
                </tbody>
              </table>
            </details>
          </div>
        ))}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 考官实操记录
function SessionsCard({ ov, meId, isStaff, onSchedule, onResult, onView }: {
  ov: Ov; meId?: string; isStaff: boolean; onSchedule: (preset?: any) => void;
  onResult: (s: any) => void; onView: (s: any) => void }) {
  const [filter, setFilter] = useState<'all' | 'scheduled' | 'completed'>('all')
  const rows = ov.sessions.filter((s: any) => filter === 'all' ? true : filter === 'scheduled' ? s.status === 'scheduled' : s.status === 'completed')
  return (
    <div className="card mb-16">
      <SectionHead title="考官实操记录 · 逐步骤观察与逐模块判定"
        sub="每场考核对应一个模块的一次入场（首考/补考），考官按文本步骤逐条记录 ok/issue，再判通过或退回；通过证据带考官、标准版本、时间与观察明细，是资格激活的唯一依据。"
        actions={<>
          <div className="pill-filter">
            <button className={filter === 'all' ? 'active' : ''} onClick={() => setFilter('all')}>全部 {ov.sessions.length}</button>
            <button className={filter === 'scheduled' ? 'active' : ''} onClick={() => setFilter('scheduled')}>待录入</button>
            <button className={filter === 'completed' ? 'active' : ''} onClick={() => setFilter('completed')}>已判定</button>
          </div>
          {isStaff && <button className="btn btn-primary btn-sm" onClick={() => onSchedule()}>＋ 约考</button>}
        </>} />
      <div className="table-wrap">
        <table className="tbl">
          <thead><tr><th>场次</th><th>学员</th><th>模块/标准</th><th>次序</th><th>考官</th><th>考核时段</th><th>工时</th><th>判定/证据</th><th>操作</th></tr></thead>
          <tbody>
            {rows.map((s: any) => (
              <tr key={s.id}>
                <td><b className="mono">{s.code}</b></td>
                <td>{s.employee_name}</td>
                <td className="small">{s.module_code} {s.module_title}<br /><span className="muted">标准 v{s.standard_version} · {s.module_key}</span></td>
                <td>{s.round_kind === 'retake' ? <ToneBadge tone="amber">补考第{s.attempt_no}次</ToneBadge> : <span className="small">首考</span>}</td>
                <td>{s.examiner_name}{s.examiner_id === meId && <ToneBadge tone="blue">我</ToneBadge>}</td>
                <td className="small nowrap">{s.scheduled_text}</td>
                <td className="mono small">{s.entry_minutes}分<br /><span className="muted">考{s.exam_duration_min}+备{s.prep_minutes}</span></td>
                <td>
                  {s.status === 'scheduled' ? <ToneBadge tone="blue">待考核录入</ToneBadge> : (
                    <>
                      {s.verdict === 'pass' ? <ToneBadge tone="green">通过</ToneBadge> : <ToneBadge tone="red">退回</ToneBadge>}
                      <div className="mt-8">{s.evidence_status === 'valid' ? <ToneBadge tone="green">证据有效</ToneBadge>
                        : s.evidence_status === 'under_review' ? <ToneBadge tone="amber">复核中</ToneBadge>
                        : <ToneBadge tone="red">已作废</ToneBadge>}</div>
                      {s.verdict === 'return' && <div className="small muted mt-8" style={{ maxWidth: 220 }}>{s.return_reason}</div>}
                    </>
                  )}
                </td>
                <td className="nowrap">
                  <button className="btn btn-xs btn-ghost" onClick={() => onView(s)}>观察明细</button>
                  {s.status === 'scheduled' && s.examiner_id === meId && (
                    <button className="btn btn-green btn-xs ml-12" onClick={() => onResult(s)}>录入判定</button>
                  )}
                </td>
              </tr>
            ))}
            {rows.length === 0 && <tr><td colSpan={9} className="empty">没有符合筛选的考核场次</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 资格详情
function QualificationsCard({ ov }: { ov: Ov }) {
  return (
    <div className="card mb-16">
      <SectionHead title="岗位资格详情 · 员工能做什么、尚缺什么、依据是什么"
        sub="资格按「员工-岗位-标准版本」授予；只有当前适用标准的全部必需模块都有有效（未复核/未作废）通过证据才 ready。部分通过可查，但不能拿来顶全岗；标准升级后按覆盖判定重新计算缺口。" />
      <div className="grid grid-2">
        {ov.enrollments.map((e: any) => {
          const rd = e.readiness
          const grants = ov.qualifications.filter((q: any) => q.employee_id === e.employee_id && q.post_id === e.post_id)
          return (
            <div key={e.id} className="tr-qual">
              <div className="flex-between wrap">
                <div><b style={{ fontSize: 15 }}>{e.employee_name}</b> <span className="muted small">{e.employee_no}</span> · {e.post_name}</div>
                {rd?.ready ? <ToneBadge tone="green">可独立排班（现行 v{rd.standard_version}）</ToneBadge>
                  : <ToneBadge tone="red">不可独立顶全岗</ToneBadge>}
              </div>
              <div className="mt-8 small">
                <b>现行标准 v{rd?.standard_version} 模块对账：</b>
                <div className="flex gap-8 wrap mt-8">
                  {rd?.modules.map((m: any) => {
                    const b = MODULE_BADGE[m.state] ?? { cls: 'badge-gray', text: m.state_label }
                    return <span key={m.module_key} className={`badge ${b.cls}`} title={m.title}>{m.code}·{b.text}</span>
                  })}
                </div>
              </div>
              <div className="tr-basis mt-12">
                <div className="small" style={{ fontWeight: 650 }}>判定依据（真实记录计算）：</div>
                <ul>
                  {rd?.basis.map((b: string, i: number) => <li key={i} className="small">{b}</li>)}
                </ul>
              </div>
              {grants.length > 0 && (
                <div className="mt-12">
                  <div className="small" style={{ fontWeight: 650, marginBottom: 6 }}>已授予资格记录：</div>
                  {grants.map((q: any) => {
                    const b = QUAL_BADGE[q.status] ?? { cls: 'badge-gray', text: q.status }
                    return (
                      <div key={q.id} className="tr-grant">
                        <div className="flex-between wrap">
                          <b className="mono small">{q.code}</b>
                          <span className={`badge ${b.cls}`}>{b.text}</span>
                        </div>
                        <div className="small muted mt-8">标准 v{q.standard_version}（{q.standard_status === 'active' ? '适用中' : '已被新版本取代'}）· 激活于 {q.activated_text}</div>
                        <div className="small mt-8">证据模块：
                          {Object.entries(q.evidence || {}).map(([k, ev]: any) => (
                            <span key={k} className="badge badge-gray" style={{ margin: '2px 4px 0 0' }} title={`${ev.code} · ${ev.examiner_name} · ${ev.decided_text}`}>
                              {k}={ev.code}·{ev.examiner_name}·v{ev.standard_version}{ev.evidence_status !== 'valid' ? `·${ev.evidence_status}` : ''}
                            </span>
                          ))}
                        </div>
                        {q.note && <div className="small muted mt-8">{q.note}</div>}
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 受影响未来班
function AffectedCard({ ov, onReplace, onMakeup }: { ov: Ov; onReplace: (s: any) => void; onMakeup: (s: any) => void }) {
  return (
    <div className="card mb-16">
      <SectionHead title="受影响的已发布未来班 · 资格待核"
        sub="标准升级或证据复核后，系统按真实资格重算已发布班次：不静默删除任何已发生/已发布值班，只把不满足现行资格的班次标为「资格待核」，由主管安排替换（走换班办理）或完成补学补考后自动解除。" />
      {ov.affected_shifts.length === 0 && <div className="alert alert-success mb-0">✅ 当前没有资格待核的已发布班次：所有在培训体系内的承担人都满足现行适用标准。</div>}
      <div className="table-wrap">
        <table className="tbl">
          <thead><tr><th>班次</th><th>时段/岗位</th><th>当前承担人</th><th>待核依据</th><th>可替换人选</th><th>处置</th></tr></thead>
          <tbody>
            {ov.affected_shifts.map((s: any) => (
              <tr key={s.shift_id}>
                <td><b className="mono">{s.code}</b><div className="small muted">{s.store_name}</div></td>
                <td className="small nowrap">{s.range_text}<br />{s.post_name}{s.is_future ? ' · 未来班' : s.is_ongoing ? ' · 在途' : ' · 已到时'}</td>
                <td><b>{s.assignee_name}</b><div className="small muted">{s.assignee_no}</div></td>
                <td className="small" style={{ maxWidth: 360 }}>
                  <div style={{ color: 'var(--red)' }}>{s.gate.message}</div>
                  <div className="mt-8">
                    {s.gate.missing_keys?.map((k: string) => <ToneBadge key={k} tone="red">缺 {k}</ToneBadge>)}
                    {s.gate.review_keys?.map((k: string) => <ToneBadge key={k} tone="amber">复核 {k}</ToneBadge>)}
                    {s.gate.failed_keys?.map((k: string) => <ToneBadge key={k} tone="red">退回 {k}</ToneBadge>)}
                  </div>
                </td>
                <td className="small">{s.replacement_candidates.length} 人（{s.replacement_candidates.slice(0, 4).map((c: any) => c.name).join('、')}{s.replacement_candidates.length > 4 ? '…' : ''}）</td>
                <td className="nowrap">
                  <button className="btn btn-amber btn-xs" onClick={() => onReplace(s)}>安排替换</button>
                  <button className="btn btn-primary btn-xs ml-12" onClick={() => onMakeup(s)}>安排补考</button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------- 证据复核
function ReviewsCard({ ov, isStaff, onResolve }: { ov: Ov; isStaff: boolean; onResolve: (r: any) => void }) {
  return (
    <div className="card mb-16">
      <SectionHead title="考核证据复核 · 考官资格回溯"
        sub="考官事后被确认当日资格无效时，其当日已签署的考核结果逐场定位并进入复核：证据不能再用于新的资格激活；原学习事实保留，系统定位到具体场次而非停用考官账号。复核可维持证据有效或作废并重考。" />
      {ov.reviews.length === 0 && <div className="empty">暂无复核单（可在演示剧本中生成「郑直第3日资格无效」场景）</div>}
      {ov.reviews.map((r: any) => {
        const b = REVIEW_BADGE[r.status] ?? { cls: 'badge-gray', text: r.status }
        return (
          <div key={r.id} className="tr-review">
            <div className="flex-between wrap">
              <div><b className="mono">{r.code}</b> <span className={`badge ${b.cls}`}>{b.text}</span>
                <span className="small muted ml-12">{r.reason}</span></div>
              <div className="small muted">触发 {r.triggered_by_name} · {r.triggered_text}</div>
            </div>
            <table className="tbl tbl-compact mt-8">
              <thead><tr><th>被复核场次</th><th>学员</th><th>模块</th><th>原判定</th><th>签署时间</th><th>原证据状态</th></tr></thead>
              <tbody>
                {r.items.map((it: any) => (
                  <tr key={it.id}>
                    <td className="mono">{it.session_code}</td>
                    <td>{it.employee_name}</td>
                    <td className="mono">{it.module_key}（第{it.day_index + 1}日）</td>
                    <td>{it.verdict === 'pass' ? <ToneBadge tone="green">通过</ToneBadge> : <ToneBadge tone="red">退回</ToneBadge>}</td>
                    <td className="small nowrap">{it.result_text}</td>
                    <td className="small">{it.prior_evidence_status}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {r.status !== 'open' && <div className="small mt-8"><b>结案结论：</b>{r.resolution}（{r.resolved_by_name} · {r.resolved_text}）</div>}
            {r.status === 'open' && isStaff && (
              <div className="mt-12"><button className="btn btn-primary btn-sm" onClick={() => onResolve(r)}>出具复核结论</button></div>
            )}
          </div>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------- 弹窗：报名
function EnrollModal({ ov, onClose, onSaved }: { ov: Ov; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const trainees = ov.employees.filter((e: any) => e.role === 'employee')
  const postsWithStandard = ov.posts.filter((p: any) => ov.standards.some((s: any) => s.post_id === p.id && s.status === 'active'))
  const [employeeId, setEmployeeId] = useState(trainees[0]?.id ?? '')
  const [postId, setPostId] = useState(postsWithStandard[0]?.id ?? 'post-kitchen')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  return (
    <Modal title="学员报名岗位培训" onClose={onClose}
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy} onClick={async () => {
          setBusy(true)
          try { await api('POST', '/training/enrollments', { employee_id: employeeId, post_id: postId, note }); toast('报名成功', 'success'); onSaved() }
          catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy(false) }
        }}>{busy ? '提交中…' : '确认报名'}</button></>}>
      <div className="field"><label>学员</label>
        <select className="input" value={employeeId} onChange={(e) => setEmployeeId(e.target.value)}>
          {trainees.map((e: any) => <option key={e.id} value={e.id}>{e.employee_no} {e.name}</option>)}
        </select></div>
      <div className="field"><label>岗位（须已有适用培训标准）</label>
        <select className="input" value={postId} onChange={(e) => setPostId(e.target.value)}>
          {postsWithStandard.map((p: any) => <option key={p.id} value={p.id}>{p.name}（{p.code}）</option>)}
        </select></div>
      <div className="field"><label>备注</label><input className="input" value={note} onChange={(e) => setNote(e.target.value)} /></div>
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：登记学习
function LearnModal({ ov, preset, onClose, onSaved }: { ov: Ov; preset: any; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const enrollments = ov.enrollments
  const [enrollmentId, setEnrollmentId] = useState(preset.enrollment?.id ?? enrollments[0]?.id ?? '')
  const enr = enrollments.find((e: any) => e.id === enrollmentId)
  const activeStd = ov.standards.find((s: any) => s.id === enr?.active_standard_id) ?? ov.standards.find((s: any) => s.post_id === enr?.post_id && s.status === 'active')
  const modules = activeStd?.modules ?? []
  const [moduleKey, setModuleKey] = useState(preset.moduleKey ?? modules[0]?.module_key ?? 'KM-01')
  const [kind, setKind] = useState<'initial' | 'remedial'>('initial')
  const [mentorId, setMentorId] = useState('emp-chen')
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const mod = modules.find((m: any) => m.module_key === moduleKey)
  return (
    <Modal title="登记学习（学员学完后由导师确认）" onClose={onClose} wide
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy} onClick={async () => {
          setBusy(true)
          try {
            await api('POST', '/training/learning', {
              enrollment_id: enrollmentId, module_key: moduleKey, kind,
              mentor_id: mentorId, duration_minutes: mod?.learn_minutes ?? 10, note,
            })
            toast('学习已登记，等待指定导师确认', 'success'); onSaved()
          } catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy(false) }
        }}>{busy ? '提交中…' : '登记学习'}</button></>}>
      <div className="form-row">
        <div className="field"><label>报名学员-岗位</label>
          <select className="input" value={enrollmentId} onChange={(e) => { setEnrollmentId(e.target.value); const en = enrollments.find((x: any) => x.id === e.target.value); const std = ov.standards.find((s: any) => s.post_id === en?.post_id && s.status === 'active'); setModuleKey(std?.modules[0]?.module_key ?? '') }}>
            {enrollments.map((e: any) => <option key={e.id} value={e.id}>{e.employee_name} · {e.post_name}（v{e.active_standard_version}）</option>)}
          </select></div>
        <div className="field"><label>模块（现行标准 v{activeStd?.version}）</label>
          <select className="input" value={moduleKey} onChange={(e) => setModuleKey(e.target.value)}>
            {modules.map((m: any) => <option key={m.id} value={m.module_key}>{m.code} {m.title}（学{m.learn_minutes}分）</option>)}
          </select></div>
      </div>
      <div className="form-row">
        <div className="field"><label>学习类型</label>
          <select className="input" value={kind} onChange={(e) => setKind(e.target.value as any)}>
            <option value="initial">初学</option><option value="remedial">补学（针对失败/作废范围）</option>
          </select></div>
        <div className="field"><label>指定带教导师（仅其可确认学习）</label>
          <select className="input" value={mentorId} onChange={(e) => setMentorId(e.target.value)}>
            {ov.employees.map((e: any) => <option key={e.id} value={e.id}>{e.employee_no} {e.name}（{e.role === 'lead' ? '现场负责人' : e.role}）</option>)}
          </select></div>
      </div>
      <div className="field"><label>备注</label><input className="input" value={note} onChange={(e) => setNote(e.target.value)} placeholder="如：针对温控复校薄弱项补学" /></div>
      <div className="alert alert-info mb-0 small">学习完成时间取当前公司时钟（可用顶部时钟控件推进到对应日/时刻）；导师确认后该模块才进入「待约考/可约考」状态。</div>
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：约考
function ScheduleModal({ ov, preset, onClose, onSaved }: { ov: Ov; preset: any; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const me = useAuth().employee
  const enrollments = ov.enrollments
  const presetEnr = enrollments.find((e: any) => e.employee_id === preset?.employee_id && e.post_id === preset?.post_id)
  const [enrollmentId, setEnrollmentId] = useState(presetEnr?.id ?? enrollments[0]?.id ?? '')
  const enr = enrollments.find((e: any) => e.id === enrollmentId)
  const activeStd = ov.standards.find((s: any) => s.id === enr?.active_standard_id) ?? ov.standards.find((s: any) => s.post_id === enr?.post_id && s.status === 'active')
  const modules = activeStd?.modules ?? []
  const firstMissing = preset?.moduleKey && modules.some((m: any) => m.module_key === preset.moduleKey) ? preset.moduleKey : modules.find((m: any) => enr?.readiness?.modules.find((x: any) => x.module_key === m.module_key && x.state !== 'passed'))?.module_key ?? modules[0]?.module_key
  const [moduleKey, setModuleKey] = useState(firstMissing ?? '')
  const nowDay = Math.floor((ov.clock?.now_min ?? 0) / 1440)
  const [day, setDay] = useState(Math.min(6, preset?.day ?? nowDay))
  const [hhmm, setHhmm] = useState('10:00')
  const [examinerId, setExaminerId] = useState('emp-zheng')
  const [prep, setPrep] = useState(5)
  const [busy, setBusy] = useState(false)
  const mod = modules.find((m: any) => m.module_key === moduleKey)
  const qualOf = (eid: string) => ov.examiner_qualifications.filter((q: any) => q.employee_id === eid && q.post_id === enr?.post_id && q.status === 'active')
  const schedMin = formTimeToMin(day, hhmm)
  return (
    <Modal title="安排模块考核（一次入场）" onClose={onClose} wide
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy || !me || !STAFF_ROLES.includes(me.role)} onClick={async () => {
          setBusy(true)
          try {
            const r = await api<any>('POST', '/training/sessions', {
              enrollment_id: enrollmentId, module_key: moduleKey, examiner_id: examinerId,
              scheduled_start_min: schedMin, exam_duration_min: mod?.exam_minutes ?? 5, prep_minutes: prep,
            })
            toast(`已约考 ${r.session.code}：${r.session.examiner_name} · ${dayLabel(day)} ${hhmm}（入场工时 ${r.session.entry_minutes} 分）`, 'success')
            onSaved()
          } catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy(false) }
        }}>{busy ? '提交中…' : '确认约考'}</button></>}>
      <div className="form-row">
        <div className="field"><label>学员报名</label>
          <select className="input" value={enrollmentId} onChange={(e) => setEnrollmentId(e.target.value)}>
            {enrollments.map((e: any) => <option key={e.id} value={e.id}>{e.employee_name} · {e.post_name}</option>)}
          </select></div>
        <div className="field"><label>考核模块（现行标准 v{activeStd?.version}）</label>
          <select className="input" value={moduleKey} onChange={(e) => setModuleKey(e.target.value)}>
            {modules.map((m: any) => <option key={m.id} value={m.module_key}>{m.code} {m.title}</option>)}
          </select></div>
      </div>
      <div className="form-row-3">
        <div className="field"><label>日期（锚点起第几天）</label>
          <select className="input" value={day} onChange={(e) => setDay(Number(e.target.value))}>
            {Array.from({ length: 7 }, (_, d) => <option key={d} value={d}>{dayLabel(d)}</option>)}
          </select></div>
        <div className="field"><label>开始时间</label><input className="input" type="time" value={hhmm} onChange={(e) => setHhmm(e.target.value)} /></div>
        <div className="field"><label>入场准备（分钟/次）</label><input className="input" type="number" min={0} value={prep} onChange={(e) => setPrep(Number(e.target.value))} /></div>
      </div>
      <div className="field"><label>独立考官（须持有覆盖该时段的资格；不得是该模块导师）</label>
        <select className="input" value={examinerId} onChange={(e) => setExaminerId(e.target.value)}>
          {ov.employees.map((e: any) => {
            const qs = qualOf(e.id)
            const covers = qs.some((q: any) => (q.standard_version == null || q.standard_version === activeStd?.version)
              && q.valid_from_min <= schedMin && (q.valid_to_min == null || q.valid_to_min >= schedMin))
            return <option key={e.id} value={e.id}>{e.employee_no} {e.name}{qs.length ? `（考官资格${covers ? '覆盖此时段' : '不覆盖此时段'}）` : '（无考官资格）'}</option>
          })}
        </select>
        <div className="small muted mt-8">提交时服务端逐场校验：考官资格覆盖考核时段、该日未被回溯无效、且考官不是该模块导师；不满足返回 422/409。</div>
      </div>
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：录入判定
function ResultModal({ session, ov, onClose, onSaved }: { session: any; ov: Ov; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  // 待录入场次尚无观察行：步骤定义取自该场次对应的标准模块；已录入过的场次则用观察明细
  const rawSteps = session.observations?.length
    ? session.observations
    : (ov.standards.find((s: any) => s.id === session.standard_id)?.modules
        .find((m: any) => m.module_key === session.module_key)?.steps ?? [])
  const steps = rawSteps.map((o: any) => ({
    id: o.step_id ?? o.id, seq: o.seq, instruction: o.instruction,
    observation: o.step_observation ?? o.observation, criterion: o.criterion, critical: !!o.critical,
  }))
  const [results, setResults] = useState<Record<string, { result: 'ok' | 'issue'; note: string }>>(
    Object.fromEntries(steps.map((o: any) => [o.id, { result: 'ok', note: '' }])))
  const [verdict, setVerdict] = useState<'pass' | 'return'>('pass')
  const [reason, setReason] = useState('')
  const [busy, setBusy] = useState(false)
  const issueCount = Object.values(results).filter((r) => r.result === 'issue').length
  return (
    <Modal title={`录入实操判定 · ${session.code} ${session.module_code} ${session.module_title}`} onClose={onClose} wide
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy || steps.length === 0} onClick={async () => {
          setBusy(true)
          try {
            await api('POST', `/training/sessions/${session.id}/result`, {
              verdict, return_reason: reason,
              observations: steps.map((o: any) => ({ step_id: o.id, ...results[o.id] })),
            })
            toast(verdict === 'pass' ? '已判通过；若模块齐套将自动激活资格' : '已判退回；仅该模块进入补学补考', verdict === 'pass' ? 'success' : 'info')
            onSaved()
          } catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy(false) }
        }}>{busy ? '提交中…' : '提交判定'}</button></>}>
      <div className="flex gap-8 wrap mb-12">
        <ToneBadge tone="blue">学员 {session.employee_name}</ToneBadge>
        <ToneBadge tone="violet">考官 {session.examiner_name}</ToneBadge>
        <ToneBadge tone="gray">标准 v{session.standard_version} · 第{session.attempt_no}次{session.round_kind === 'retake' ? '补考' : '首考'}</ToneBadge>
        <span className="small muted">{session.scheduled_text} · 考核 {session.exam_duration_min} 分钟 · 共 {steps.length} 个步骤</span>
      </div>
      {steps.length === 0 && <div className="alert alert-error">未找到该模块的步骤定义，无法录入观察。</div>}
      <div className="tr-obs-list">
        {steps.map((o: any) => (
          <div key={o.id} className={`tr-obs-row ${results[o.id]?.result === 'issue' ? 'is-issue' : ''}`}>
            <div className="tr-obs-head">
              <b>步骤 {o.seq}{o.critical && <ToneBadge tone="red">关键</ToneBadge>}</b>
              <div className="flex gap-8">
                <label className="small flex gap-8"><input type="radio" name={`r-${o.id}`} checked={results[o.id]?.result === 'ok'}
                  onChange={() => setResults({ ...results, [o.id]: { ...results[o.id], result: 'ok' } })} /> 合格</label>
                <label className="small flex gap-8"><input type="radio" name={`r-${o.id}`} checked={results[o.id]?.result === 'issue'}
                  onChange={() => setResults({ ...results, [o.id]: { ...results[o.id], result: 'issue' } })} /> 不达标</label>
              </div>
            </div>
            <div className="small">{o.instruction}</div>
            <div className="small muted">观察点：{o.observation}</div>
            <div className="small"><b>判定条件：</b>{o.criterion}</div>
            <input className="input mt-8" placeholder="观察记录备注（可选）" value={results[o.id]?.note ?? ''}
              onChange={(e) => setResults({ ...results, [o.id]: { ...results[o.id], note: e.target.value } })} />
          </div>
        ))}
      </div>
      <div className="form-row mt-12">
        <div className="field"><label>总判定</label>
          <select className="input" value={verdict} onChange={(e) => setVerdict(e.target.value as any)}>
            <option value="pass">通过（全部步骤合格）</option>
            <option value="return">退回（明确缺口，补学后补考）</option>
          </select></div>
        <div className="field"><label>退回原因 / 缺口说明（退回时必填或有 issue）</label>
          <input className="input" value={reason} onChange={(e) => setReason(e.target.value)} placeholder="如：温控偏差未复校，需补学温控复校" /></div>
      </div>
      {issueCount > 0 && verdict === 'pass' && <div className="alert alert-error mb-0">当前有 {issueCount} 个步骤记为不达标，与「通过」矛盾，服务端将拒绝；请改判退回。</div>}
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：场次观察明细
function SessionDetailModal({ session, ov, onClose }: { session: any; ov: Ov; onClose: () => void }) {
  const stu = ov.employees.find((e: any) => e.id === session.employee_id)
  return (
    <Modal wide title={`考核记录 ${session.code}`} onClose={onClose} footer={<button className="btn btn-primary" onClick={onClose}>关闭</button>}>
      <div className="kv mb-12">
        <dt>学员</dt><dd>{session.employee_name}（{stu?.employee_no ?? session.employee_id}）</dd>
        <dt>模块</dt><dd>{session.module_code} {session.module_title}（标准 v{session.standard_version}，{session.module_key}）</dd>
        <dt>考官</dt><dd>{session.examiner_name}（{session.examiner_id}）</dd>
        <dt>时间/工时</dt><dd>{session.scheduled_text}；考核 {session.exam_duration_min} + 入场准备 {session.prep_minutes} = {session.entry_minutes} 分钟</dd>
        <dt>结论</dt><dd>{session.status === 'scheduled' ? '待录入' : `${session.verdict === 'pass' ? '通过' : '退回'} @ ${session.result_text}；证据 ${session.evidence_status}`}</dd>
        {session.return_reason && <><dt>退回原因</dt><dd>{session.return_reason}</dd></>}
      </div>
      <h4 className="mb-8">逐步骤观察记录（{session.observations?.length ?? 0}）</h4>
      {(!session.observations || session.observations.length === 0) && <div className="empty">该场次尚未录入观察（待考核）</div>}
      {session.observations?.map((o: any) => (
        <div key={o.id} className={`tr-obs-row ${o.result === 'issue' ? 'is-issue' : ''}`}>
          <div className="flex-between"><b>步骤 {o.seq}{o.critical && <ToneBadge tone="red">关键</ToneBadge>}</b>
            {o.result === 'ok' ? <ToneBadge tone="green">观察合格</ToneBadge> : <ToneBadge tone="red">观察不达标</ToneBadge>}</div>
          <div className="small mt-8">{o.instruction}</div>
          <div className="small muted">观察点：{o.step_observation} ｜ 判定：{o.criterion}</div>
          {o.note && <div className="small mt-8">记录：{o.note}</div>}
        </div>
      ))}
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：覆盖判定
function CoverageModal({ standard, onClose, onSaved }: { standard: any; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const [rows, setRows] = useState<Record<string, { covered: boolean; rationale: string }>>(() => {
    const init: Record<string, { covered: boolean; rationale: string }> = {}
    for (const m of standard.modules) {
      const existing = standard.coverage?.find((c: any) => c.module_key === m.module_key)
      init[m.module_key] = existing
        ? { covered: existing.covered, rationale: existing.rationale }
        : { covered: m.is_new_in_version ? false : true, rationale: m.is_new_in_version
            ? '新版本新增要求，旧标准无对应文本步骤与观察记录，不能覆盖，须补学补考'
            : '模块文本步骤、观察点与判定条件与既有版本一致，既有有效通过证据可覆盖' }
    }
    return init
  })
  const [busy, setBusy] = useState(false)
  return (
    <Modal title={`标准 v${standard.version} 既有证据覆盖判定`} onClose={onClose} wide
      footer={<><button className="btn btn-ghost" onClick={onClose}>取消</button>
        <button className="btn btn-primary" disabled={busy} onClick={async () => {
          setBusy(true)
          try {
            await api('POST', `/training/standards/${standard.id}/coverage`, {
              items: standard.modules.map((m: any) => ({
                module_key: m.module_key, covered: rows[m.module_key].covered,
                source_standard_id: 'std-post-kitchen-v1', source_module_key: m.module_key,
                rationale: rows[m.module_key].rationale,
              })),
            })
            toast('覆盖判定已保存；系统据此生成各员工需补模块', 'success'); onSaved()
          } catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy(false) }
        }}>{busy ? '保存中…' : '保存覆盖判定'}</button></>}>
      <div className="alert alert-warn">负责人必须说明每个模块的既有证据能否覆盖；<b>不能仅改模块标题</b>。判为「不覆盖」的模块会进入相关员工的需补清单与未来班待核依据。</div>
      {standard.modules.map((m: any) => (
        <div key={m.id} className="tr-cov-row">
          <div className="flex-between wrap">
            <b>{m.code} {m.title}{m.is_new_in_version && <ToneBadge tone="violet">本版新增</ToneBadge>}</b>
            <div className="flex gap-8">
              <label className="small flex gap-8"><input type="radio" name={`cov-${m.module_key}`} checked={rows[m.module_key].covered}
                onChange={() => setRows({ ...rows, [m.module_key]: { ...rows[m.module_key], covered: true } })} /> 既有证据可覆盖</label>
              <label className="small flex gap-8"><input type="radio" name={`cov-${m.module_key}`} checked={!rows[m.module_key].covered}
                onChange={() => setRows({ ...rows, [m.module_key]: { ...rows[m.module_key], covered: false } })} /> 不可覆盖·须补</label>
            </div>
          </div>
          <textarea className="input mt-8" rows={2} value={rows[m.module_key].rationale}
            onChange={(e) => setRows({ ...rows, [m.module_key]: { ...rows[m.module_key], rationale: e.target.value } })} />
        </div>
      ))}
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：安排替换
function ReplaceModal({ shift, ov, onClose, onNav, onSaved }: { shift: any; ov: Ov; onClose: () => void; onNav: (p: string) => void; onSaved: () => void }) {
  const toast = useToast()
  const { employee } = useAuth()
  const candidates = shift.replacement_candidates?.length ? shift.replacement_candidates : ov.employees.filter((e: any) => e.role === 'employee')
  const [replacementId, setReplacementId] = useState(candidates[0]?.id ?? '')
  const [busy, setBusy] = useState(false)
  const [createdId, setCreatedId] = useState<string | null>(null)
  async function create() {
    setBusy(true)
    try {
      const body: any = { kind: 'delegate', orig_shift_id: shift.shift_id, replacement_employee_id: replacementId }
      // 员工只能以本人名义发起；管理角色代操作时显式指定当前责任人
      if (employee?.role !== 'employee') body.requester_id = shift.assignee_id
      const r = await api<any>('POST', '/swaps', body)
      setCreatedId(r.id)
      toast(`替换代班 ${r.code} 已发起；还需接人同意、主管批准后责任才更换`, 'success')
    } catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy(false) }
  }
  return (
    <Modal title={`安排替换 · ${shift.code}（${shift.range_text}）`} onClose={onClose}
      footer={createdId
        ? <><button className="btn btn-ghost" onClick={onClose}>关闭</button>
          <button className="btn btn-primary" onClick={() => { onClose(); onNav(`/swaps/${createdId}`) }}>前往换班办理（同意/批准）→</button></>
        : <><button className="btn btn-ghost" onClick={onClose}>取消</button>
          <button className="btn btn-amber" disabled={busy} onClick={create}>{busy ? '发起中…' : '发起替换代班'}</button></>}>
      <div className="alert alert-warn">该班当前责任人 <b>{shift.assignee_name}</b> 资格待核（{shift.gate.message}）。
        替换走既有换班协议：选择有现行培训资格或有效岗位技能的接人，发起单向代班，经接人同意、主管批准并通过整周规则复核后原子换责；班次本身不删除。</div>
      <div className="field"><label>替换人选（按资格证据筛选）</label>
        <select className="input" value={replacementId} onChange={(e) => setReplacementId(e.target.value)}>
          {candidates.map((c: any) => <option key={c.id} value={c.id}>{c.name}（{c.employee_no}）— {c.basis === 'training_qualification' ? '现行培训资格' : '有效岗位技能'}</option>)}
        </select></div>
      {createdId && <div className="alert alert-success mb-0">代班申请已创建。请继续在换班详情中完成 {ov.employees.find((e: any) => e.id === replacementId)?.name} 的同意与主管批准。</div>}
    </Modal>
  )
}

// ---------------------------------------------------------------- 弹窗：复核结论
function ReviewModal({ review, onClose, onSaved }: { review: any; onClose: () => void; onSaved: () => void }) {
  const toast = useToast()
  const [resolution, setResolution] = useState('')
  const [busy, setBusy] = useState<'uphold' | 'overturn' | ''>('')
  async function resolve(decision: 'uphold' | 'overturn') {
    setBusy(decision)
    try {
      await api('POST', `/training/reviews/${review.id}/resolve`, {
        decision, resolution: resolution || (decision === 'uphold' ? '复核维持：观察记录与步骤证据完整，证据恢复有效' : '复核不通过：考官当日资格无效，签署证据作废，相关模块重新考核'),
      })
      toast(decision === 'uphold' ? '复核维持，证据恢复；资格将按齐套情况恢复' : '复核不通过，证据作废；相关模块须补考', 'success')
      onSaved()
    } catch (e: any) { toast(e?.detail?.message ?? e.message, 'error'); setBusy('') }
  }
  return (
    <Modal title={`证据复核 ${review.code}`} onClose={onClose}
      footer={<><button className="btn btn-ghost" onClick={onClose}>关闭</button>
        <button className="btn btn-green" disabled={!!busy} onClick={() => resolve('uphold')}>{busy === 'uphold' ? '处理中…' : '✔ 维持证据有效'}</button>
        <button className="btn btn-red" disabled={!!busy} onClick={() => resolve('overturn')}>{busy === 'overturn' ? '处理中…' : '⛔ 证据不予维持（作废重考）'}</button></>}>
      <div className="alert alert-warn">{review.reason}</div>
      <table className="tbl mb-12">
        <thead><tr><th>场次</th><th>学员</th><th>模块</th><th>判定</th></tr></thead>
        <tbody>{review.items.map((it: any) => (
          <tr key={it.id}><td className="mono">{it.session_code}</td><td>{it.employee_name}</td><td className="mono">{it.module_key}</td>
            <td>{it.verdict === 'pass' ? <ToneBadge tone="green">通过</ToneBadge> : <ToneBadge tone="red">退回</ToneBadge>}</td></tr>
        ))}</tbody>
      </table>
      <div className="field"><label>复核结论说明</label><textarea className="input" rows={3} value={resolution} onChange={(e) => setResolution(e.target.value)} /></div>
    </Modal>
  )
}
