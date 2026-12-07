import { useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useAuth } from '../auth'
import { useToast } from '../components/common'

const ACCOUNTS = [
  { no: 'S001', name: '林知夏', role: '排班员', hint: '编周表/发布/推进时钟/剧本' },
  { no: 'S002', name: '周砚', role: '主管', hint: '审查并批准换班/安排替换' },
  { no: 'S003', name: '陈岸', role: '现场负责人', hint: '交接双确认；兼任带教导师与考官资格' },
  { no: 'S004', name: '顾培', role: '培训负责人', hint: '定义标准模块/覆盖判定/复核考官资格' },
  { no: 'S101', name: '沈一（A）', role: '员工', hint: '周一/周五换班主角' },
  { no: 'S102', name: '韩二（B）', role: '员工', hint: '周一互换对手' },
  { no: 'S103', name: '楚三（C）', role: '员工', hint: '周五互换对手' },
  { no: 'S104', name: '孟四（D）', role: '员工', hint: '跨午夜夜班/代班' },
  { no: 'S106', name: '赵六（F）', role: '员工', hint: '技能中途到期演示' },
  { no: 'S107', name: '钱七（G）', role: '备用员工', hint: '并发竞争接人/培训待核班替换' },
  { no: 'S109', name: '郑直', role: '独立考官', hint: '苗芽 M1/M2首考/M3；第3日资格事后被复核' },
  { no: 'S110', name: '严谨', role: '独立考官', hint: 'M2 补考与 v2 新模块主考' },
  { no: 'S111', name: '苗芽', role: '新学员', hint: '三模块随学随考/模块2失败补学复考主线' },
  { no: 'S112', name: '童同', role: '学员', hint: 'v1/v2 多标准混合证据' },
]

export default function Login() {
  const { login } = useAuth()
  const nav = useNavigate()
  const loc = useLocation() as any
  const toast = useToast()
  const [no, setNo] = useState('S101')
  const [pwd, setPwd] = useState('demo1234')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  async function doLogin(employeeNo?: string) {
    const useNo = employeeNo ?? no
    setBusy(true); setErr('')
    try {
      const emp = await login(useNo, pwd || 'demo1234')
      toast(`欢迎，${emp.name}（${emp.role}）`, 'success')
      nav(loc.state?.from && loc.state.from !== '/login' ? loc.state.from : '/', { replace: true })
    } catch (e: any) {
      setErr(e?.message ?? '登录失败')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login-wrap">
      <div className="login-card">
        <div className="login-logo">🏪</div>
        <h1 style={{ fontSize: 21, marginBottom: 6 }}>星桥门店 · 排班与换班办理</h1>
        <p className="muted small" style={{ marginBottom: 18 }}>
          排班员编周表 · 员工确认承诺并发起代班/双向换班 · 主管复核 · 现场负责人记录实际接班
        </p>
        {err && <div className="alert alert-error">{err}</div>}
        <form onSubmit={(e) => { e.preventDefault(); doLogin() }}>
          <div className="field">
            <label>工号</label>
            <input className="input" value={no} onChange={(e) => setNo(e.target.value)} placeholder="如 S101" autoComplete="username" />
          </div>
          <div className="field">
            <label>密码（所有演示账号均为 demo1234）</label>
            <input className="input" type="password" value={pwd} onChange={(e) => setPwd(e.target.value)} autoComplete="current-password" />
          </div>
          <button className="btn btn-primary" style={{ width: '100%', padding: '10px' }} disabled={busy}>
            {busy ? '登录中…' : '登录'}
          </button>
        </form>
        <div className="mt-16">
          <div className="small muted" style={{ marginBottom: 6 }}>测试账号（点击卡片直接登录，密码 demo1234）：</div>
          <div className="account-chips">
            {ACCOUNTS.map((a) => (
              <button key={a.no} className="account-chip" title={a.hint} onClick={() => { setNo(a.no); doLogin(a.no) }} disabled={busy}>
                <b>{a.no}</b> {a.name} · {a.role}
              </button>
            ))}
          </div>
        </div>
        <div className="alert alert-info mt-16 mb-0" style={{ fontSize: 12 }}>
          排班演示：用 <b>S001 林知夏（排班员）</b> 登录后在「总览」点击 <b>一键加载演示剧本</b>；
          岗位带教演示：用 <b>S004 顾培（培训负责人）</b> 登录后进入「岗位带教」点击
          <b> ▶ 加载培训演示剧本</b>，可看苗芽三模块随学随考、模块2失败补学复考、标准升级缺安全模块、
          考官资格回溯复核与受影响未来班全链路。
        </div>
      </div>
    </div>
  )
}
