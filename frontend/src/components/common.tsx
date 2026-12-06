import { useEffect, type ReactNode } from 'react'
import { statusPill } from '../auth'

export function Pill({ status, text }: { status: string; text?: string }) {
  const s = statusPill(status)
  return <span className={`pill pill-${s.cls}`}>{text || s.label}</span>
}

export function Modal({
  open, title, onClose, children, wide,
}: { open: boolean; title: string; onClose: () => void; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
    }
  }, [open, onClose])
  if (!open) return null
  return (
    <div className="modal-mask" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose() }}>
      <div className={`modal ${wide ? 'modal-wide' : ''}`} role="dialog" aria-modal="true">
        <div className="modal-head">
          <h3>{title}</h3>
          <button className="icon-btn" onClick={onClose} aria-label="关闭">✕</button>
        </div>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  )
}

export function Loading({ text = '加载中…' }: { text?: string }) {
  return <div className="state-box"><span className="spinner" />{text}</div>
}

export function ErrorBox({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="alert alert-error">
      <span>⚠️ {message}</span>
      {onRetry && <button className="btn btn-sm btn-ghost" onClick={onRetry}>重试</button>}
    </div>
  )
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="state-box empty">
      <div className="empty-icon">🎬</div>
      <div><strong>{title}</strong></div>
      {hint && <div className="muted small">{hint}</div>}
    </div>
  )
}

export function Field({ label, children, hint }: { label: string; children: ReactNode; hint?: string }) {
  return (
    <label className="field">
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  )
}

export function ImageThumb({ src, alt, onOpen }: { src: string | null | undefined; alt: string; onOpen?: (src: string) => void }) {
  if (!src) return <div className="img-thumb img-thumb-empty">无示意图</div>
  return (
    <button type="button" className="img-thumb-wrap" onClick={() => onOpen?.(src)} title="点击查看大图">
      <img className="img-thumb" src={src} alt={alt} loading="lazy" />
    </button>
  )
}

export function Lightbox({ src, onClose }: { src: string | null; onClose: () => void }) {
  if (!src) return null
  return (
    <div className="lightbox" onClick={onClose}>
      <img src={src} alt="示意图大图" onClick={(e) => e.stopPropagation()} />
      <button className="lightbox-close" onClick={onClose}>✕ 关闭</button>
    </div>
  )
}
