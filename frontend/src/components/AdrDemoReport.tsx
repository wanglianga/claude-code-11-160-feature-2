import type { AdrDemoReport } from '../types'
import { Pill } from './common'

/** 台词补录（ADR）一键演示报告：核对点时间线 + 替换清单/组织对比/选用历史汇总。 */
export default function AdrDemoReportView({ report, onClose }: { report: AdrDemoReport; onClose?: () => void }) {
  const failed = report.checkpoints.filter((c) => !c.passed)
  const { final } = report
  const actual = final.panel.actual
  return (
    <div className="mt16">
      <div className={`alert ${report.all_checkpoints_passed ? 'alert-ok' : 'alert-error'}`}>
        <span>
          {report.all_checkpoints_passed
            ? `✅ 补录规定场景演示全部 ${report.checkpoints.length} 个核对点通过，系统已停留在演示终态（可到对白清单继续核对）。`
            : `⚠️ 有 ${failed.length} 个核对点未通过，请查看下方红色条目。`}
        </span>
        {onClose && <button className="btn btn-sm btn-ghost" onClick={onClose}>收起报告</button>}
      </div>

      <div className="grid grid-4 mt12">
        <div className="stat-tile accent-green"><div className="stat-value">{report.checkpoints.filter((c) => c.passed).length}/{report.checkpoints.length}</div><div className="stat-label">核对点通过</div></div>
        <div className="stat-tile accent-blue"><div className="stat-value">{final.replacement_list.length}</div><div className="stat-label">正式替换清单条目</div></div>
        <div className="stat-tile"><div className="stat-value">{actual.starts}</div><div className="stat-label">实际起录次数（{actual.recordings} 录次）</div></div>
        <div className="stat-tile accent-amber"><div className="stat-value">{final.selections_history.length}</div><div className="stat-label">选用记录（含撤换/冲突留痕）</div></div>
      </div>

      <div className="grid grid-2 mt16">
        <div className="card">
          <div className="card-head"><div className="card-title">🧪 场景核对时间线</div></div>
          <div style={{ maxHeight: 560, overflowY: 'auto', paddingRight: 6 }}>
            {report.checkpoints.map((c, i) => (
              <div key={i} className={`checkpoint ${c.passed ? 'pass' : 'fail'}`}>
                <span className="cp-icon">{c.passed ? '✓' : '✕'}</span>
                <div className="flex1">
                  <div className="cp-beat">{c.beat}</div>
                  <div className="cp-title">{c.title}</div>
                  <div className="cp-detail">期望：{c.expectation}</div>
                  <div className="cp-detail">实际：{c.actual}</div>
                </div>
              </div>
            ))}
          </div>
        </div>

        <div className="flex" style={{ flexDirection: 'column', gap: 16 }}>
          <div className="card">
            <div className="card-head"><div className="card-title">📦 正式替换清单（仅获准句）</div></div>
            {final.replacement_list.map((e) => (
              <div key={e.line_id} className="replace-entry">
                <div className="between">
                  <div><span className="pill pill-blue">第{e.seq}句</span> <strong>{e.character_name}</strong> <Pill status={e.effective ? 'current' : 'recheck'} text={e.effective ? '有效采用' : '需重核'} /></div>
                  {e.recording && <span className="small muted mono">R{e.recording.take_no} · {e.recording.duration_ms}ms</span>}
                </div>
                <div className="small mt8">{e.current_text}</div>
                <div className="trace-chain mt8">
                  🔎 选用 #{e.selection.id} → 录次 R{e.recording?.take_no} → 原条次 <span className="mono">{e.trace.source_take_code}</span> ｜ {e.trace.source_ref}
                </div>
              </div>
            ))}
          </div>

          <div className="card">
            <div className="card-head"><div className="card-title">⚖️ 组织做工（逐句实现 vs 组录对照）</div></div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>方案</th><th>起录</th><th>实录句数</th><th>占用</th><th>需到场角色</th></tr></thead>
                <tbody>
                  <tr>
                    <td>逐句（实现）</td><td>{final.panel.planned.per_line.starts}</td>
                    <td>{final.panel.planned.per_line.lines_recorded}</td>
                    <td className="mono">{final.panel.planned.per_line.occupation_seconds}s</td>
                    <td>{final.panel.planned.per_line.characters_needed.join('、')}</td>
                  </tr>
                  <tr>
                    <td>组录（对照）</td><td>{final.panel.planned.group.starts}</td>
                    <td>{final.panel.planned.group.lines_recorded}</td>
                    <td className="mono">{final.panel.planned.group.occupation_seconds}s</td>
                    <td>{final.panel.planned.group.characters_needed.join('、')}</td>
                  </tr>
                  <tr>
                    <td><strong>实际发生</strong></td><td>{actual.starts}</td>
                    <td>{actual.recorded_lines}</td>
                    <td className="mono">≈{actual.occupation_seconds}s</td>
                    <td>{actual.actors.join('、') || '—'}</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <div className="card-head"><div className="card-title">🗂 选用历史（当前/撤换/冲突均可查）</div></div>
            {final.selections_history.map((s) => (
              <div key={s.id} className="change-item">
                <div className="change-title">
                  选用 #{s.id} · R{s.recording_brief.take_no}（{s.recording_brief.actor_name}） <Pill status={s.status} />
                </div>
                <div className="change-meta">{s.editor_name}{s.superseded_by_name ? ` ｜ 被 ${s.superseded_by_name} 撤换` : ''}</div>
                <div className="change-desc">{s.reason}{s.supersede_reason ? ` ｜ 撤换原因：${s.supersede_reason}` : ''}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}
