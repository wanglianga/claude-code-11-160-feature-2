import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth'
import type { Asset, Requirement, Scene, ScriptBundle, Shot, StoryState } from '../types'
import { CATEGORY_LABEL } from '../auth'
import { ErrorBox, Loading, Lightbox, Modal } from '../components/common'

const IMAGE_OPTIONS = [
  { src: '/images/poster.svg', label: '系统封面 / 海报' },
  { src: '/images/s01-night-shop.svg', label: 'S01 夜雨归店 · 面馆夜景' },
  { src: '/images/cup-intact-right.svg', label: '伤前 · 右手持完整杯' },
  { src: '/images/cup-broken-left.svg', label: '伤后 · 左手持破杯' },
  { src: '/images/coat-buttons.svg', label: '大衣纽扣五扣/缺扣对照' },
  { src: '/images/envelope.svg', label: '跨场共用泛黄信封' },
  { src: '/images/s03-climax.svg', label: 'S03 灯下碎杯高潮' },
  { src: '/images/s04-morning.svg', label: 'S04 清晨余波' },
]

const GALLERY = [
  { src: '/images/poster.svg', title: '《灯下碎杯》封面', desc: '完整杯与破杯、右手与左手的核心对照。' },
  { src: '/images/s01-night-shop.svg', title: 'S01 夜雨归店', desc: '暖窗、雨幕、柜台；林岚右手持完整杯，信封刚放上柜台左侧。' },
  { src: '/images/cup-intact-right.svg', title: '伤前连续性示意图', desc: 'S03-PRE：右手（无伤）+ 完整青瓷杯 + 杯柄朝右；附 6 项核对清单。' },
  { src: '/images/cup-broken-left.svg', title: '伤后连续性示意图', desc: 'S03-POST：右手红痕、左手持带杯柄破杯、碎瓷茶渍布局。' },
  { src: '/images/coat-buttons.svg', title: '大衣纽扣对照', desc: '同一资产 coat-zhou：伤前/S02 五扣齐全；伤后/S05 缺第二颗，不得恢复。' },
  { src: '/images/envelope.svg', title: '跨场共用信封', desc: 'letter-yellow 绑定 S01→S02→S04→S05，变化登记沿资产传播。' },
  { src: '/images/s03-climax.svg', title: 'S03 灯下碎杯高潮', desc: '同一镜头编号下两种剧情状态；编号相同不等于接得上。' },
  { src: '/images/s04-morning.svg', title: 'S04 清晨余波', desc: '次日纱布右手、左手收碎片、信封仍在柜台；时间跳转允许换装。' },
]

type ModalState =
  | { kind: 'scene-create' }
  | { kind: 'scene-edit'; scene: Scene }
  | { kind: 'state-create'; scene: Scene }
  | { kind: 'req-create'; scene: Scene; state?: StoryState }
  | { kind: 'req-edit'; req: Requirement }
  | { kind: 'shot-create'; scene: Scene }
  | { kind: 'shot-edit'; shot: Shot }
  | null

export default function ScriptPage() {
  const { user } = useAuth()
  const isAd = user?.role === 'ad'
  const [tab, setTab] = useState<'script' | 'edit' | 'gallery'>('script')
  const [data, setData] = useState<ScriptBundle | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [lightbox, setLightbox] = useState<string | null>(null)
  const [modal, setModal] = useState<ModalState>(null)
  const [notice, setNotice] = useState('')

  const load = async () => {
    setLoading(true)
    try {
      setData(await api.script())
    } catch (e) {
      setError(e instanceof Error ? e.message : '加载失败')
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { load() }, [])

  const reload = async () => { await load(); setModal(null); setNotice('已保存并刷新') }

  if (loading) return <Loading text="正在加载虚构剧本…" />
  if (error || !data) return <ErrorBox message={error || '无数据'} onRetry={load} />

  return (
    <div>
      <div className="page-head">
        <h1 className="page-title">📖 虚构剧本《灯下碎杯》与镜头编排</h1>
        <p className="page-desc">
          原创虚构短片（5 个剧情场次、6 个剧情状态、36 项连续性要求、12 个镜头计划）。
          场次按 <strong>故事顺序</strong> 编号；拍摄日日期独立，实际开拍可倒序。示意图为自制 SVG，可在确认板中作为对照。
        </p>
      </div>

      <div className="tabs">
        <button className={`tab ${tab === 'script' ? 'active' : ''}`} onClick={() => setTab('script')}>剧本全文</button>
        <button className={`tab ${tab === 'edit' ? 'active' : ''}`} onClick={() => setTab('edit')}>场次与镜头编排{!isAd ? '（只读）' : ''}</button>
        <button className={`tab ${tab === 'gallery' ? 'active' : ''}`} onClick={() => setTab('gallery')}>示意图库（{GALLERY.length}）</button>
      </div>

      {notice && <div className="alert alert-ok">✅ {notice}</div>}

      {tab === 'script' && <ScriptView data={data} onImage={setLightbox} />}
      {tab === 'gallery' && (
        <div className="gallery-grid">
          {GALLERY.map((g) => (
            <figure className="gallery-item" key={g.src}>
              <img src={g.src} alt={g.title} loading="lazy" onClick={() => setLightbox(g.src)} />
              <figcaption><h4>{g.title}</h4><p>{g.desc}</p></figcaption>
            </figure>
          ))}
        </div>
      )}
      {tab === 'edit' && (
        <EditorView data={data} isAd={!!isAd} modal={modal} setModal={setModal} onSaved={reload} />
      )}

      <Lightbox src={lightbox} onClose={() => setLightbox(null)} />
    </div>
  )
}

/* ---------------- 剧本全文 ---------------- */
function ScriptView({ data, onImage }: { data: ScriptBundle; onImage: (src: string) => void }) {
  const scenes = [...data.scenes].sort((a, b) => a.story_order - b.story_order)
  return (
    <div>
      <div className="card" style={{ marginBottom: 18, padding: 0, overflow: 'hidden' }}>
        <img src="/images/poster.svg" alt="海报" style={{ width: '100%', maxHeight: 300, objectFit: 'cover', display: 'block', cursor: 'zoom-in' }} onClick={() => onImage('/images/poster.svg')} />
      </div>
      {scenes.map((s) => (
        <section className="script-scene" key={s.id}>
          <div className="script-scene-head">
            <div className="scene-code-badge">{s.code}</div>
            <div className="flex1">
              <h2 style={{ fontSize: 19 }}>{s.title}
                <span className="pill pill-blue" style={{ marginLeft: 10 }}>故事顺序 #{s.story_order}</span>
              </h2>
              <div className="small muted mt8">📍 {s.location}　｜　🕰️ {s.time_label}</div>
              <p className="small mt8" style={{ marginBottom: 0 }}>{s.synopsis}</p>
              <div className="mt8" style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {s.states.map((st) => <span key={st.id} className="pill pill-warn">{st.label}（{st.code}）</span>)}
              </div>
            </div>
            {s.reference_image && <img className="scene-ref-img" src={s.reference_image} alt={s.title} onClick={() => onImage(s.reference_image!)} />}
          </div>
          <pre className="script-text">{s.script_text}</pre>
        </section>
      ))}
    </div>
  )
}

/* ---------------- 编排编辑器 ---------------- */
function EditorView({
  data, isAd, modal, setModal, onSaved,
}: {
  data: ScriptBundle
  isAd: boolean
  modal: ModalState
  setModal: (m: ModalState) => void
  onSaved: () => Promise<void>
}) {
  const [selectedId, setSelectedId] = useState<number>(data.scenes.find((s) => s.code === 'S03')?.id ?? data.scenes[0].id)
  const scene = useMemo(() => data.scenes.find((s) => s.id === selectedId) ?? data.scenes[0], [data, selectedId])

  return (
    <div className="grid" style={{ gridTemplateColumns: '300px minmax(0,1fr)', alignItems: 'start' }}>
      <div className="card">
        <div className="card-head">
          <div className="card-title">场次（故事顺序）</div>
          {isAd && <button className="btn btn-sm btn-primary" onClick={() => setModal({ kind: 'scene-create' })}>＋ 场次</button>}
        </div>
        <div className="editor-scene-list">
          {[...data.scenes].sort((a, b) => a.story_order - b.story_order).map((s) => (
            <div key={s.id} className={`editor-scene-item ${s.id === scene.id ? 'active' : ''}`} onClick={() => setSelectedId(s.id)}>
              <div className="between">
                <strong className="mono">{s.code}</strong>
                <span className="pill pill-muted">#{s.story_order}</span>
              </div>
              <div style={{ fontWeight: 700, marginTop: 3 }}>{s.title}</div>
              <div className="small muted">{s.states.length} 个剧情状态 · {s.requirements.length} 项要求</div>
            </div>
          ))}
        </div>
      </div>

      <div>
        {!isAd && <div className="alert alert-info">👁️ 当前账号为只读角色；编场与镜头仅导演助理（ad）可操作。你仍可查看全部结构与示意图。</div>}
        <div className="card">
          <div className="card-head">
            <div>
              <div className="card-title">{scene.code} · {scene.title}</div>
              <div className="card-sub">{scene.location} ｜ {scene.time_label} ｜ 故事顺序 #{scene.story_order}</div>
            </div>
            {isAd && <button className="btn btn-sm btn-ghost" onClick={() => setModal({ kind: 'scene-edit', scene })}>编辑场次</button>}
          </div>

          {scene.states.map((st) => {
            const reqs = scene.requirements.filter((r) => r.state_id === st.id).sort((a, b) => a.sort_order - b.sort_order)
            return (
              <div key={st.id} className="mt16" style={{ borderTop: '1px dashed var(--line-strong)', paddingTop: 14 }}>
                <div className="between">
                  <h3 style={{ fontSize: 15 }}>
                    剧情状态：<span className="pill pill-warn">{st.label}</span>
                    <span className="small muted mono" style={{ marginLeft: 6 }}>{st.code}</span>
                  </h3>
                  {isAd && (
                    <div className="flex gap8">
                      <button className="btn btn-xs btn-ghost" onClick={() => setModal({ kind: 'req-create', scene, state: st })}>＋ 要求</button>
                    </div>
                  )}
                </div>
                <p className="small muted">{st.description}</p>
                {reqs.map((r) => (
                  <div className="req-row-editor" key={r.id}>
                    {r.reference_image
                      ? <img className="req-thumb" src={r.reference_image} alt="" onClick={() => window.open(r.reference_image!, '_blank')} style={{ cursor: 'zoom-in' }} />
                      : <div className="req-thumb" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#b7b09a', fontSize: 11 }}>无图</div>}
                    <div className="flex1">
                      <div className="req-code-line">
                        <strong className="mono small">{r.code}</strong>
                        <span className={`cat-badge cat-${r.category}`}>{CATEGORY_LABEL[r.category] || r.category}</span>
                        <span className="pill pill-muted">责任：{r.owner_dept}</span>
                        {!r.active && <span className="pill pill-bad">已停用</span>}
                      </div>
                      <div style={{ fontWeight: 700, fontSize: 13.5 }}>{r.title}</div>
                      <div className="small muted">{r.detail}</div>
                    </div>
                    {isAd && <button className="btn btn-xs btn-ghost" onClick={() => setModal({ kind: 'req-edit', req: r })}>编辑</button>}
                  </div>
                ))}
                {reqs.length === 0 && <div className="small muted">该状态暂无连续性要求。</div>}
              </div>
            )
          })}

          <ShotsEditor data={data} scene={scene} isAd={isAd} setModal={setModal} />
          {isAd && (
            <div className="mt16">
              <button className="btn btn-ghost btn-sm" onClick={() => setModal({ kind: 'state-create', scene })}>＋ 为该场次新增剧情状态</button>
            </div>
          )}
        </div>
      </div>

      {modal?.kind === 'scene-create' && <SceneForm onClose={() => setModal(null)} onSaved={onSaved} />}
      {modal?.kind === 'scene-edit' && <SceneForm scene={modal.scene} onClose={() => setModal(null)} onSaved={onSaved} />}
      {modal?.kind === 'state-create' && <StateForm scene={modal.scene} onClose={() => setModal(null)} onSaved={onSaved} />}
      {modal?.kind === 'req-create' && <ReqForm data={data} scene={modal.scene} state={modal.state} onClose={() => setModal(null)} onSaved={onSaved} />}
      {modal?.kind === 'req-edit' && <ReqForm data={data} req={modal.req} onClose={() => setModal(null)} onSaved={onSaved} />}
      {modal?.kind === 'shot-create' && <ShotForm data={data} scene={modal.scene} onClose={() => setModal(null)} onSaved={onSaved} />}
      {modal?.kind === 'shot-edit' && <ShotForm data={data} shot={modal.shot} onClose={() => setModal(null)} onSaved={onSaved} />}
    </div>
  )
}

/* 镜头列表：script bundle 的 Scene 序列化不含 shots，改为从 board? 这里直接用 /api/meta/script 没有 shots。
   为避免额外请求，镜头编排放在 Board 页的选择器之外——这里通过 api.board 取全部镜头。 */
function ShotsEditor({ data: _data, scene, isAd, setModal }: {
  data: ScriptBundle; scene: Scene; isAd: boolean;
  setModal: (m: ModalState) => void
}) {
  const [shots, setShots] = useState<Shot[]>([])
  useEffect(() => {
    api.board().then((b) => setShots(b.shots.filter((s) => s.scene_id === scene.id))).catch(() => undefined)
  }, [scene.id])
  return (
    <div className="mt16" style={{ borderTop: '2px solid var(--line)', paddingTop: 14 }}>
      <div className="between">
        <h3 style={{ fontSize: 15 }}>🎥 镜头计划（明确属于本场次与剧情状态）</h3>
        {isAd && <button className="btn btn-sm btn-primary" onClick={() => setModal({ kind: 'shot-create', scene })}>＋ 镜头</button>}
      </div>
      {shots.map((s) => (
        <div className="req-row-editor" key={s.id}>
          <div className="flex1">
            <div className="req-code-line">
              <strong className="mono small">{s.code}</strong>
              <span className="pill pill-blue">{s.shot_size}</span>
              <span className="pill pill-muted">{s.state_label}</span>
              <span className="small muted">调度序 #{s.planned_order}</span>
            </div>
            <div className="small">{s.description}</div>
          </div>
          {isAd && <button className="btn btn-xs btn-ghost" onClick={() => setModal({ kind: 'shot-edit', shot: s })}>编辑 / 改场</button>}
        </div>
      ))}
      {shots.length === 0 && <div className="small muted">本场次暂无镜头。</div>}
    </div>
  )
}

/* ---------------- 表单弹窗 ---------------- */
function ModalForm({ title, onClose, onSubmit, children, wide }: {
  title: string; onClose: () => void; onSubmit: () => Promise<void> | void; children: React.ReactNode; wide?: boolean
}) {
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  return (
    <Modal open title={title} onClose={onClose} wide={wide}>
      <form onSubmit={async (e) => {
        e.preventDefault(); setErr(''); setBusy(true)
        try { await onSubmit() } catch (ex) { setErr(ex instanceof Error ? ex.message : '保存失败'); setBusy(false) }
      }}>
        {children}
        {err && <div className="alert alert-error">⚠️ {err}</div>}
        <div className="modal-foot" style={{ padding: '14px 0 0' }}>
          <button type="button" className="btn btn-ghost" onClick={onClose}>取消</button>
          <button type="submit" className="btn btn-primary" disabled={busy}>{busy ? '保存中…' : '保存'}</button>
        </div>
      </form>
    </Modal>
  )
}

function SceneForm({ scene, onClose, onSaved }: { scene?: Scene; onClose: () => void; onSaved: () => Promise<void> }) {
  const [f, setF] = useState({
    code: scene?.code || '', title: scene?.title || '', story_order: scene?.story_order ?? 99,
    location: scene?.location || '', time_label: scene?.time_label || '', synopsis: scene?.synopsis || '',
    script_text: scene?.script_text || '', reference_image: scene?.reference_image || '',
  })
  const set = (k: string, v: unknown) => setF((p) => ({ ...p, [k]: v }))
  return (
    <ModalForm title={scene ? `编辑场次 ${scene.code}` : '新增场次'} onClose={onClose}
      onSubmit={async () => {
        const body = { ...f, story_order: Number(f.story_order), reference_image: f.reference_image || null }
        if (scene) await api.patchScene(scene.id, body)
        else await api.createScene(body)
        await onSaved()
      }}>
      <div className="form-row">
        <label className="field"><span className="field-label">场次编号（唯一，如 S06）</span>
          <input className="input" value={f.code} disabled={!!scene} onChange={(e) => set('code', e.target.value)} required /></label>
        <label className="field"><span className="field-label">故事顺序（决定回看顺序）</span>
          <input className="input" type="number" value={f.story_order} onChange={(e) => set('story_order', e.target.value)} required /></label>
      </div>
      <label className="field"><span className="field-label">场次标题</span><input className="input" value={f.title} onChange={(e) => set('title', e.target.value)} required /></label>
      <div className="form-row">
        <label className="field"><span className="field-label">地点</span><input className="input" value={f.location} onChange={(e) => set('location', e.target.value)} /></label>
        <label className="field"><span className="field-label">故事时间（如 雨夜 22:20）</span><input className="input" value={f.time_label} onChange={(e) => set('time_label', e.target.value)} /></label>
      </div>
      <label className="field"><span className="field-label">剧情梗概</span><textarea className="input" rows={2} value={f.synopsis} onChange={(e) => set('synopsis', e.target.value)} /></label>
      <label className="field"><span className="field-label">剧本正文（支持换行）</span><textarea className="input" rows={7} value={f.script_text} onChange={(e) => set('script_text', e.target.value)} /></label>
      <ImagePathField value={f.reference_image} onChange={(v) => set('reference_image', v)} />
    </ModalForm>
  )
}

function StateForm({ scene, onClose, onSaved }: { scene: Scene; onClose: () => void; onSaved: () => Promise<void> }) {
  const [f, setF] = useState({ code: '', label: '', story_order: scene.states.length + 1, description: '' })
  return (
    <ModalForm title={`为 ${scene.code} 新增剧情状态`} onClose={onClose}
      onSubmit={async () => {
        await api.createState(scene.id, { ...f, story_order: Number(f.story_order) })
        await onSaved()
      }}>
      <div className="form-row">
        <label className="field"><span className="field-label">状态代码（如 PRE / POST）</span><input className="input" value={f.code} onChange={(e) => setF({ ...f, code: e.target.value })} required /></label>
        <label className="field"><span className="field-label">状态名（如 伤后）</span><input className="input" value={f.label} onChange={(e) => setF({ ...f, label: e.target.value })} required /></label>
      </div>
      <label className="field"><span className="field-label">场内顺序</span><input className="input" type="number" value={f.story_order} onChange={(e) => setF({ ...f, story_order: Number(e.target.value) })} /></label>
      <label className="field"><span className="field-label">状态描述（角色/衣装/道具条件）</span><textarea className="input" rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
    </ModalForm>
  )
}

function ReqForm({ data, scene, state, req, onClose, onSaved }: {
  data: ScriptBundle
  scene?: Scene
  state?: StoryState
  req?: Requirement
  onClose: () => void
  onSaved: () => Promise<void>
}) {
  const initialSceneId = req?.scene_id ?? scene?.id ?? data.scenes[0].id
  const [sceneId, setSceneId] = useState(initialSceneId)
  const sceneObj = data.scenes.find((s) => s.id === sceneId)!
  const [stateId, setStateId] = useState(req?.state_id ?? state?.id ?? sceneObj.states[0]?.id ?? 0)
  const [f, setF] = useState({
    code: req?.code || '', category: req?.category || 'prop', title: req?.title || '',
    detail: req?.detail || '', owner_dept: req?.owner_dept || 'props', sort_order: req?.sort_order ?? 0,
    reference_image: req?.reference_image || '', asset_id: req?.asset_id ? String(req.asset_id) : '',
    character_id: req?.character_id ? String(req.character_id) : '', active: req?.active ?? true,
  })
  const set = (k: string, v: unknown) => setF((p) => ({ ...p, [k]: v }))
  const assets: Asset[] = data.assets
  return (
    <ModalForm title={req ? `编辑要求 ${req.code}` : '新增连续性要求'} onClose={onClose} wide
      onSubmit={async () => {
        const body = {
          scene_id: sceneId, state_id: stateId, code: f.code, category: f.category, title: f.title,
          detail: f.detail, owner_dept: f.owner_dept, sort_order: Number(f.sort_order),
          reference_image: f.reference_image || null,
          asset_id: f.asset_id ? Number(f.asset_id) : null,
          character_id: f.character_id ? Number(f.character_id) : null,
          ...(req ? { active: f.active } : {}),
        }
        if (req) await api.patchRequirement(req.id, body)
        else await api.createRequirement(body)
        await onSaved()
      }}>
      <div className="form-row">
        <label className="field"><span className="field-label">所属场次</span>
          <select className="input" value={sceneId} onChange={(e) => {
            const sid = Number(e.target.value); setSceneId(sid)
            const sc = data.scenes.find((s) => s.id === sid)!
            setStateId(sc.states[0]?.id ?? 0)
          }}>
            {data.scenes.map((s) => <option key={s.id} value={s.id}>{s.code} {s.title}</option>)}
          </select></label>
        <label className="field"><span className="field-label">剧情状态</span>
          <select className="input" value={stateId} onChange={(e) => setStateId(Number(e.target.value))}>
            {sceneObj.states.map((st) => <option key={st.id} value={st.id}>{st.label}（{st.code}）</option>)}
          </select></label>
      </div>
      <div className="form-row">
        <label className="field"><span className="field-label">要求编号</span><input className="input mono" value={f.code} onChange={(e) => set('code', e.target.value)} placeholder="如 S03-POST-R07" required /></label>
        <label className="field"><span className="field-label">类别</span>
          <select className="input" value={f.category} onChange={(e) => set('category', e.target.value)}>
            <option value="character">角色状态</option><option value="costume">衣装</option>
            <option value="prop">道具</option><option value="action">动作关系</option>
          </select></label>
      </div>
      <label className="field"><span className="field-label">短标题</span><input className="input" value={f.title} onChange={(e) => set('title', e.target.value)} required /></label>
      <label className="field"><span className="field-label">完整要求（角色/衣装/道具/动作关系的具体条件）</span>
        <textarea className="input" rows={3} value={f.detail} onChange={(e) => set('detail', e.target.value)} /></label>
      <div className="form-row">
        <label className="field"><span className="field-label">责任确认部门</span>
          <select className="input" value={f.owner_dept} onChange={(e) => set('owner_dept', e.target.value)}>
            <option value="wardrobe">服装造型（wardrobe）</option>
            <option value="props">道具（props）</option>
            <option value="script">场记（script）</option>
          </select></label>
        <label className="field"><span className="field-label">排序</span><input className="input" type="number" value={f.sort_order} onChange={(e) => set('sort_order', e.target.value)} /></label>
      </div>
      <div className="form-row">
        <label className="field"><span className="field-label">绑定实物资产（变化传播用，可空）</span>
          <select className="input" value={f.asset_id} onChange={(e) => set('asset_id', e.target.value)}>
            <option value="">— 不绑定资产 —</option>
            {assets.map((a) => <option key={a.id} value={a.id}>{a.name}{a.shared ? '（跨场共用）' : ''}</option>)}
          </select></label>
        <label className="field"><span className="field-label">关联角色（可空）</span>
          <select className="input" value={f.character_id} onChange={(e) => set('character_id', e.target.value)}>
            <option value="">— 无 —</option>
            {data.characters.map((c) => <option key={c.id} value={c.id}>{c.name}（{c.code}）</option>)}
          </select></label>
      </div>
      <ImagePathField value={f.reference_image} onChange={(v) => set('reference_image', v)} />
      {req && <label className="check-row"><input type="checkbox" checked={f.active} onChange={(e) => set('active', e.target.checked)} /> 要求有效（停用后不再参与开拍校验）</label>}
    </ModalForm>
  )
}

function ShotForm({ data, scene, shot, onClose, onSaved }: {
  data: ScriptBundle; scene?: Scene; shot?: Shot; onClose: () => void; onSaved: () => Promise<void>
}) {
  const [sceneId, setSceneId] = useState(shot?.scene_id ?? scene?.id ?? data.scenes[0].id)
  const sceneObj = data.scenes.find((s) => s.id === sceneId)!
  const [stateId, setStateId] = useState(shot?.state_id ?? scene?.states[0]?.id ?? sceneObj.states[0]?.id ?? 0)
  const [f, setF] = useState({
    code: shot?.code || '', seq: shot?.seq ?? 1, shot_size: shot?.shot_size || '中景',
    description: shot?.description || '', planned_order: shot?.planned_order ?? 1,
  })
  const set = (k: string, v: unknown) => setF((p) => ({ ...p, [k]: v }))
  return (
    <ModalForm title={shot ? `编辑镜头 ${shot.code}（可改场）` : '新增镜头计划'} onClose={onClose}
      onSubmit={async () => {
        const body = {
          scene_id: sceneId, state_id: stateId, code: f.code, seq: Number(f.seq),
          shot_size: f.shot_size, description: f.description, planned_order: Number(f.planned_order),
        }
        if (shot) await api.patchShot(shot.id, body)
        else await api.createShot(body)
        await onSaved()
      }}>
      <div className="form-row">
        <label className="field"><span className="field-label">所属场次（改场会使旧例外失效）</span>
          <select className="input" value={sceneId} onChange={(e) => {
            const sid = Number(e.target.value); setSceneId(sid)
            const sc = data.scenes.find((s) => s.id === sid)!
            setStateId(sc.states[0]?.id ?? 0)
          }}>
            {data.scenes.map((s) => <option key={s.id} value={s.id}>{s.code} {s.title}</option>)}
          </select></label>
        <label className="field"><span className="field-label">剧情状态</span>
          <select className="input" value={stateId} onChange={(e) => setStateId(Number(e.target.value))}>
            {sceneObj.states.map((st) => <option key={st.id} value={st.id}>{st.label}（{st.code}）</option>)}
          </select></label>
      </div>
      <div className="form-row">
        <label className="field"><span className="field-label">镜头编号（唯一）</span><input className="input mono" value={f.code} onChange={(e) => set('code', e.target.value)} placeholder="如 S06-MAIN-01" required /></label>
        <label className="field"><span className="field-label">景别</span>
          <select className="input" value={f.shot_size} onChange={(e) => set('shot_size', e.target.value)}>
            {['全景', '远景', '中景', '近景', '特写', '大特写', '过肩', '俯拍'].map((x) => <option key={x}>{x}</option>)}
          </select></label>
      </div>
      <label className="field"><span className="field-label">镜头内容 / 调度说明</span><textarea className="input" rows={3} value={f.description} onChange={(e) => set('description', e.target.value)} /></label>
      <div className="form-row">
        <label className="field"><span className="field-label">镜头内序号</span><input className="input" type="number" value={f.seq} onChange={(e) => set('seq', e.target.value)} /></label>
        <label className="field"><span className="field-label">拍摄日调度顺序（可与故事顺序不同）</span><input className="input" type="number" value={f.planned_order} onChange={(e) => set('planned_order', e.target.value)} /></label>
      </div>
    </ModalForm>
  )
}

function ImagePathField({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  return (
    <label className="field">
      <span className="field-label">示意图路径（可从库中选择或填写 /images/...）</span>
      <select className="input" value={IMAGE_OPTIONS.some((i) => i.src === value) ? value : ''} onChange={(e) => onChange(e.target.value)}>
        <option value="">— 无示意图 —</option>
        {IMAGE_OPTIONS.map((i) => <option key={i.src} value={i.src}>{i.label}（{i.src}）</option>)}
      </select>
      {value && <img src={value} alt="预览" style={{ width: 180, borderRadius: 8, border: '1px solid var(--line)', marginTop: 6 }} />}
    </label>
  )
}
