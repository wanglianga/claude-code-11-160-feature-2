import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useDayId } from '../useDay'
import { fmtClock, fmtTime } from '../auth'
import type { ReviewBundle, StoryNode, Take } from '../types'
import { ErrorBox, Loading, Lightbox, Pill } from '../components/common'

export default function ReviewPage() {
  const dayId = useDayId()
  const [data, setData] = useState<ReviewBundle | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [img, setImg] = useState<string | null>(null)

  const load = useCallback(async () => {
    if (!dayId) return
    setLoading(true)
    try { setData(await api.review(dayId)) }
    catch (e) { setError(e instanceof Error ? e.message : '加载失败') }
    finally { setLoading(false) }
  }, [dayId])
  useEffect(() => { load() }, [load])

  if (loading) return <Loading text="正在按故事顺序整理条次…" />
  if (error || !data) return <ErrorBox message={error || '无数据'} onRetry={load} />

  return (
    <div>
      <div className="page-head">
        <h1 className="page-title">🔗 故事顺序衔接回看</h1>
        <p className="page-desc">
          按剧情故事先后（S01→S05、场内伤前→伤后）组织场次状态、镜头与条次，判断哪些条次能衔接；
          下方另列<strong>实际开机顺序</strong>，直观呈现倒序拍摄。镜头编号相同不代表接得上，必须看状态与确认。
        </p>
      </div>

      <div className="grid grid-4">
        <div className="stat-tile"><div className="stat-value">{data.summary.node_count}</div><div className="stat-label">故事状态节点</div></div>
        <div className="stat-tile accent-green"><div className="stat-value">{data.summary.connected}</div><div className="stat-label">可衔接（有可用条且无待复核）</div></div>
        <div className="stat-tile accent-amber"><div className="stat-value">{data.summary.review}</div><div className="stat-label">含待复核条次</div></div>
        <div className="stat-tile accent-red"><div className="stat-value">{data.summary.missing}</div><div className="stat-label">尚无可用条</div></div>
      </div>

      <div className="grid grid-board mt16" style={{ gridTemplateColumns: 'minmax(0,1fr) 380px' }}>
        {/* 故事顺序时间线 */}
        <div className="card">
          <div className="card-head"><div className="card-title">📖 故事顺序 · 场次状态链</div></div>
          {data.story_nodes.map((n) => <ChainNode key={n.state_id} node={n} onImage={setImg} />)}
        </div>

        {/* 实际拍摄顺序 */}
        <div className="card" style={{ alignSelf: 'start', position: 'sticky', top: 84 }}>
          <div className="card-head">
            <div className="card-title">🎬 本日实际开机顺序</div>
            <span className="pill pill-blue">{data.shoot_order.length} 条</span>
          </div>
          <p className="small muted">拍摄顺序由开机时间决定，与故事顺序无关；保存后重新进入仍保留。</p>
          {data.shoot_order.length === 0 && <div className="muted small">本拍摄日还没有条次。</div>}
          {data.shoot_order.map((t, i) => <ShootOrderItem key={t.id} take={t} index={i + 1} />)}
          <Link className="btn btn-sm btn-ghost mt12" to="/takes">到场记条次页处理复核 →</Link>
        </div>
      </div>

      <Lightbox src={img} onClose={() => setImg(null)} />
    </div>
  )
}

function ChainNode({ node, onImage }: { node: StoryNode; onImage: (s: string) => void }) {
  const icon = node.chain_status === 'connected' ? '✓' : node.chain_status === 'review' ? '!' : '?'
  return (
    <div className={`chain-node ${node.chain_status}`}>
      <div className="chain-dot">{icon}</div>
      <div className="chain-head">
        <strong className="mono" style={{ fontSize: 15 }}>{node.scene_code}</strong>
        <h3 style={{ fontSize: 16 }}>{node.scene_title}</h3>
        <Pill status={node.chain_status} />
        <span className="pill pill-warn">{node.state_label}（{node.state_code}）</span>
        <span className="small muted">故事顺序 #{node.story_order} ｜ {node.time_label}</span>
        {node.reference_image && <img className="chain-scene-img" src={node.reference_image} alt={node.scene_title} onClick={() => onImage(node.reference_image!)} />}
      </div>
      <p className="small muted" style={{ marginTop: -4 }}>{node.state_description}</p>

      {node.shots.map((sn) => (
        <div key={sn.shot.id} className="take-card" style={{ marginBottom: 10 }}>
          <div className="take-head">
            <span className="take-code">{sn.shot.code}</span>
            <span className="pill pill-muted">{sn.shot.shot_size}</span>
            {sn.has_exception && <span className="pill pill-warn">含例外条</span>}
            {sn.has_pending && <Pill status="pending_review" />}
            {sn.has_failed && <Pill status="failed" />}
            <span className="small muted">{sn.shot.description}</span>
          </div>
          {sn.takes.length === 0 && <div className="small muted">尚未拍摄。</div>}
          {sn.takes.map((t) => <ChainTake key={t.id} t={t} />)}
        </div>
      ))}
    </div>
  )
}

function ChainTake({ t }: { t: Take }) {
  return (
    <div style={{ borderTop: '1px dashed var(--line)', padding: '8px 0', display: 'flex', gap: 8, alignItems: 'flex-start', flexWrap: 'wrap' }}>
      <span className="mono small" style={{ fontWeight: 800, minWidth: 150 }}>{t.code}</span>
      <Pill status={t.status} />
      <Pill status={t.verdict} />
      <Pill status={t.review_status} />
      {t.exception_snapshot.length > 0 && <span className="pill pill-warn">例外×{t.exception_snapshot.length}</span>}
      <span className="small muted" style={{ flex: 1, minWidth: 200 }}>
        {t.usable_range ? `可用：${t.usable_range}` : t.deviation ? `偏差：${t.deviation}` : '已记录'}
        {t.review_note && <span style={{ color: 'var(--amber)' }}> ｜复核：{t.review_note.split('\n').pop()}</span>}
      </span>
      <span className="small muted nowrap">{fmtTime(t.started_at)}</span>
    </div>
  )
}

function ShootOrderItem({ take: t, index }: { take: Take; index: number }) {
  return (
    <div className="shoot-order-item">
      <span className="order-num">{index}</span>
      <div className="flex1">
        <div className="between">
          <strong className="mono small">{t.code}</strong>
          <span className="small muted">{fmtClock(t.started_at)}</span>
        </div>
        <div className="small">{t.scene_code} {t.scene_title} · 故事 #{t.story_order} · {t.state_label}</div>
        <div className="flex gap8 mt8" style={{ flexWrap: 'wrap' }}>
          <Pill status={t.status} />
          <Pill status={t.verdict} />
          <Pill status={t.review_status} />
        </div>
      </div>
    </div>
  )
}
