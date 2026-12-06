import { useState } from 'react'
import type { DemoReport } from '../types'
import { Lightbox } from './common'

/** 一键演示的结构化检查报告：18 个核对点 + 最终许可/待复核/待办/衔接汇总。 */
export default function DemoReportView({ report }: { report: DemoReport }) {
  const [img, setImg] = useState<string | null>(null)
  const failed = report.checkpoints.filter((c) => !c.passed)
  return (
    <div className="mt16">
      <div className={`alert ${report.all_checkpoints_passed ? 'alert-ok' : 'alert-error'}`}>
        <span>
          {report.all_checkpoints_passed
            ? `✅ 规定场景演示全部 ${report.checkpoints.length} 个核对点通过，系统状态已停留在演示终态（可到各页面继续操作）。`
            : `⚠️ 有 ${failed.length} 个核对点未通过，请查看下方红色条目。`}
        </span>
      </div>

      <div className="grid grid-4 mt12">
        <div className="stat-tile accent-green"><div className="stat-value">{report.checkpoints.filter((c) => c.passed).length}/{report.checkpoints.length}</div><div className="stat-label">核对点通过</div></div>
        <div className="stat-tile accent-amber"><div className="stat-value">{report.final.stats.pending_review_count}</div><div className="stat-label">待复核条次</div></div>
        <div className="stat-tile accent-red"><div className="stat-value">{report.final.stats.disputed_count}</div><div className="stat-label">未决冲突</div></div>
        <div className="stat-tile accent-blue"><div className="stat-value">{report.final.stats.take_count}</div><div className="stat-label">生成条次</div></div>
      </div>

      <div className="grid grid-2 mt16">
        <div className="card">
          <div className="card-head"><div className="card-title">🧪 场景核对时间线</div></div>
          <div style={{ maxHeight: 520, overflowY: 'auto', paddingRight: 6 }}>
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
            <div className="card-head"><div className="card-title">🚦 各镜头最终开拍许可</div></div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>镜头</th><th>状态</th><th>确认/项</th><th>例外</th></tr></thead>
                <tbody>
                  {report.final.permissions.map((p) => (
                    <tr key={p.shot_code}>
                      <td>
                        <strong className="mono small">{p.shot_code}</strong>
                        <div className="small muted">{p.scene} · {p.state}</div>
                        {!p.can_start && p.blockers.length > 0 && (
                          <div className="small" style={{ color: 'var(--red)' }}>阻断：{p.blockers.join(', ')}</div>
                        )}
                      </td>
                      <td>{p.can_start
                        ? <span className="pill pill-ok">可开拍</span>
                        : <span className="pill pill-bad">被阻</span>}</td>
                      <td className="mono">{p.confirmed}/{p.required}</td>
                      <td>{p.exceptions > 0 ? <span className="pill pill-warn">{p.exceptions}</span> : <span className="muted">—</span>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <div className="card-head"><div className="card-title">🔎 待复核条次（原记录保留）</div></div>
            {report.final.pending_review_takes.length === 0 && <div className="muted small">无</div>}
            {report.final.pending_review_takes.map((t) => (
              <div key={t.code} className="change-item late">
                <div className="change-title">🎞️ {t.code} <span className="pill pill-warn">待复核</span></div>
                <div className="change-meta">所属镜头 {t.shot}</div>
                <div className="change-desc">{t.review_note}</div>
              </div>
            ))}
          </div>

          <div className="card">
            <div className="card-head"><div className="card-title">📋 部门待办（当前布置）</div></div>
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th>要求</th><th>部门</th><th>状态</th></tr></thead>
                <tbody>
                  {report.final.department_todos.map((t) => (
                    <tr key={t.requirement_id}>
                      <td><strong className="mono small">{t.code}</strong>
                        <div className="small muted">{t.scene_code}·{t.state_label} {t.title}</div></td>
                      <td>{t.owner_dept}</td>
                      <td><span className={`pill pill-${t.status === 'pending' ? 'muted' : 'warn'}`}>{t.status_label}</span></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>

      <div className="card mt16">
        <div className="card-title">🔗 故事顺序衔接汇总与实际拍摄顺序</div>
        <div className="kv-grid mt12">
          <div className="kv"><div className="k">故事状态节点</div><div className="v">{report.final.story_chain.node_count}</div></div>
          <div className="kv"><div className="k">可衔接</div><div className="v" style={{ color: 'var(--green)' }}>{report.final.story_chain.connected}</div></div>
          <div className="kv"><div className="k">待复核衔接</div><div className="v" style={{ color: 'var(--amber)' }}>{report.final.story_chain.review}</div></div>
          <div className="kv"><div className="k">尚无可用条</div><div className="v" style={{ color: 'var(--red)' }}>{report.final.story_chain.missing}</div></div>
        </div>
        <div className="mt12 small">
          <strong>实际开机顺序（不按故事顺序）：</strong>
          <span className="mono">{report.final.shoot_order_codes.join(' → ')}</span>
        </div>
        <div className="mt12">
          <img src="/images/s03-climax.svg" alt="碎杯高潮示意图" style={{ maxWidth: 420, borderRadius: 12, border: '1px solid var(--line)', cursor: 'zoom-in' }}
            onClick={() => setImg('/images/s03-climax.svg')} />
        </div>
      </div>
      <Lightbox src={img} onClose={() => setImg(null)} />
    </div>
  )
}
