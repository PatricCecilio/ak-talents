import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getNotifications, readAllNotifications, readNotification } from '../services/clientLinkService'
import { formatDateTime } from '../services/pipelineFormat'
import type { NotificationsResponse, PanelNotification } from '../types/pipeline'
import { PANEL_BASE } from './panelFormat'
import { panelFocus } from './panelStyles'

const POLL_MS = 60_000

// Notices for the team (the client decided on the presentation link). Checked every minute while the tab is open.
export function NotificationsBell() {
  const navigate = useNavigate()
  const [data, setData] = useState<NotificationsResponse>({ unread: 0, items: [] })
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)

  const load = useCallback(() => {
    if (document.visibilityState === 'hidden') return
    getNotifications()
      .then(setData)
      .catch(() => undefined)
  }, [])

  useEffect(() => {
    load()
    const timer = window.setInterval(load, POLL_MS)
    document.addEventListener('visibilitychange', load)
    return () => {
      window.clearInterval(timer)
      document.removeEventListener('visibilitychange', load)
    }
  }, [load])

  useEffect(() => {
    if (!open) return
    const onDown = (event: MouseEvent) => {
      if (box.current && !box.current.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onDown)
    document.addEventListener('keydown', onKey)
    return () => {
      document.removeEventListener('mousedown', onDown)
      document.removeEventListener('keydown', onKey)
    }
  }, [open])

  function go(item: PanelNotification) {
    setOpen(false)
    if (!item.read) readNotification(item.id).then(setData).catch(() => undefined)
    if (item.application_id) navigate(`${PANEL_BASE}/candidaturas/${item.application_id}`)
    else if (item.job_id) navigate(`${PANEL_BASE}/vagas/${item.job_id}`)
  }

  const label = data.unread ? `Avisos: ${data.unread} não ${data.unread === 1 ? 'lido' : 'lidos'}` : 'Avisos'
  return (
    <div ref={box} className="relative">
      <button
        type="button"
        aria-label={label}
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
        className={`relative grid h-10 w-10 place-items-center rounded-lg border border-slate-200 bg-white text-ink-950 transition hover:border-gold-500 ${panelFocus}`}
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden="true">
          <path d="M6 9a6 6 0 1 1 12 0c0 5 2 6.5 2 6.5H4S6 14 6 9Z" strokeLinejoin="round" />
          <path d="M10 19a2 2 0 0 0 4 0" strokeLinecap="round" />
        </svg>
        {data.unread ? (
          <span className="absolute -right-1.5 -top-1.5 grid h-5 min-w-5 place-items-center rounded-full bg-red-600 px-1 text-[11px] font-bold text-white">{data.unread}</span>
        ) : null}
      </button>
      {open ? (
        <div className="absolute right-0 top-12 z-50 w-[min(24rem,calc(100vw-2rem))] overflow-hidden rounded-2xl border border-[#e7e1d6] bg-white shadow-2xl">
          <div className="flex items-center justify-between gap-2 border-b border-[#efe9df] px-4 py-3">
            <p className="font-display text-base font-bold text-ink-950">Avisos</p>
            {data.unread ? (
              <button type="button" className={`text-sm font-semibold text-gold-800 hover:text-ink-950 ${panelFocus}`} onClick={() => readAllNotifications().then(setData).catch(() => undefined)}>
                Marcar todos como lidos
              </button>
            ) : null}
          </div>
          {data.items.length ? (
            <ul className="max-h-[60svh] overflow-y-auto">
              {data.items.map((item) => (
                <li key={item.id}>
                  <button type="button" onClick={() => go(item)} className={`flex w-full gap-3 px-4 py-3 text-left text-sm transition hover:bg-[#faf8f4] ${panelFocus}`}>
                    <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${item.read ? 'bg-transparent' : item.kind === 'client_rejected' ? 'bg-red-500' : 'bg-emerald-600'}`} aria-hidden="true" />
                    <span className="min-w-0">
                      <span className={`block leading-5 ${item.read ? 'text-ink-700' : 'font-semibold text-ink-950'}`}>{item.message}</span>
                      <span className="mt-0.5 block text-xs text-ink-600">{formatDateTime(item.created_at)}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : (
            <p className="px-4 py-6 text-sm text-ink-600">Nenhum aviso por enquanto. Quando o cliente decidir pelo link, aparece aqui.</p>
          )}
        </div>
      ) : null}
    </div>
  )
}
