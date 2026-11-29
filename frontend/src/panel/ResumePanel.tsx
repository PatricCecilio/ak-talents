import type { ChangeEvent } from 'react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { RESUME_ACCEPT, RESUME_FORMATS_TEXT, formatFileSize, resumeFileError, resumeOrigin, resumeTypeLabel } from '../services/resumeFile'
import {
  getPanelResumeLink,
  openResumeInNewTab,
  openResumeLink,
  removePanelResume,
  uploadPanelResume,
  type PanelResumeSource,
} from '../services/resumeService'
import type { ResumeFile, ResumeLink } from '../types/user'
import { PanelCard, PanelIcon } from './PanelUi'
import { panelFocus } from './panelStyles'

interface ResumePanelProps {
  file: ResumeFile | null | undefined
  /** Same access rule as the page it is on (the application or the candidate profile). */
  source: PanelResumeSource
  candidateName: string
  /** The file storage is on (/public/features resume_upload): the team can attach, replace and remove. */
  canEdit: boolean
  onChange: (file: ResumeFile | null) => void
  className?: string
  /** Height of the PDF/photo area (the default fits most screens; the page can make it fill a column). */
  viewerClassName?: string
}

type Action = 'download' | 'fullscreen' | 'upload' | 'remove'
type SignedLink = { key: string; value: ResumeLink; at: number }
type Feedback = { tone: 'success' | 'error'; text: string } | null
// A link is used again only while it still has 30 s left (they last 5 minutes).
const LINK_MARGIN_MS = 30_000
// Built-in PDF viewers only work well on computers; phones get a card with "Abrir em tela cheia".
// Browser PDF viewer: no thumbnails sidebar, page fitted to the width (a fragment: never sent to the bucket).
const PDF_VIEW = '#navpanes=0&view=FitH'
const WIDE_SCREEN = '(min-width: 768px) and (hover: hover) and (pointer: fine)'

const actionButton = `inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-ink-950 transition hover:border-gold-500 disabled:cursor-wait disabled:opacity-60 ${panelFocus}`
const dangerButton = `inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg border border-red-200 bg-white px-3 text-sm font-semibold text-red-700 transition hover:bg-red-50 disabled:cursor-wait disabled:opacity-60 ${panelFocus}`
const dangerSolidButton = `inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg bg-red-600 px-3 text-sm font-semibold text-white transition hover:bg-red-700 ${panelFocus}`
const navySmallButton = `inline-flex min-h-10 items-center justify-center gap-1.5 rounded-lg bg-ink-950 px-3 text-sm font-semibold text-white transition hover:bg-ink-800 ${panelFocus}`
const navyButton = `inline-flex min-h-11 items-center justify-center gap-2 rounded-lg bg-ink-950 px-4 text-sm font-semibold text-white transition hover:bg-ink-800 disabled:cursor-wait disabled:opacity-60 ${panelFocus}`

function useWideScreen(): boolean {
  const query = () => typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia(WIDE_SCREEN).matches
  const [wide, setWide] = useState(query)
  useEffect(() => {
    if (typeof window.matchMedia !== 'function') return
    const media = window.matchMedia(WIDE_SCREEN)
    const update = () => setWide(media.matches)
    media.addEventListener('change', update)
    return () => media.removeEventListener('change', update)
  }, [])
  return wide
}

// The candidate's résumé file shown in the page: PDF in the browser's own viewer, photos as an image, Word files with
// "Baixar" (no third-party viewer). Links are signed on the spot for 5 minutes and asked again when they expire.
export function ResumePanel({ file, source, candidateName, canEdit, onChange, className = '', viewerClassName = 'h-[72vh] min-h-[26rem]' }: ResumePanelProps) {
  const wide = useWideScreen()
  const inputRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<Action | null>(null)
  const [done, setDone] = useState<Action | null>(null)
  const [feedback, setFeedback] = useState<Feedback>(null)
  const [confirming, setConfirming] = useState<'replace' | 'remove' | null>(null)
  // Links are kept with the file and page they belong to, so a new file never shows an old link.
  const [link, setLink] = useState<SignedLink | null>(null)
  const [linkError, setLinkError] = useState<{ key: string; text: string } | null>(null)
  const [retry, setRetry] = useState(0)
  // A newer link asked for "Tela cheia": kept apart so the PDF already open in the page does not reload.
  const refreshed = useRef<SignedLink | null>(null)

  const isImage = file?.type === 'jpg' || file?.type === 'png'
  const isPdf = file?.type === 'pdf'
  const showsInPage = Boolean(file) && (isImage || (isPdf && wide))
  const fileKey = file ? `${file.name}|${file.size}|${file.uploaded_at ?? ''}` : ''
  const sourceKey = `${source.kind}:${source.id}`
  const linkKey = `${sourceKey}|${fileKey}`
  const requestKey = showsInPage ? `${linkKey}|${retry}` : ''
  const shownLink = link && link.key === requestKey ? link : null
  const shownError = linkError && linkError.key === requestKey ? linkError.text : ''

  useEffect(() => {
    if (!requestKey) return
    let active = true
    getPanelResumeLink(source, 'inline')
      .then((value) => {
        if (active) setLink({ key: requestKey, value, at: Date.now() })
      })
      .catch((err: unknown) => {
        if (active) setLinkError({ key: requestKey, text: err instanceof Error ? err.message : 'Não foi possível abrir o currículo.' })
      })
    return () => {
      active = false
    }
    // source is read through requestKey (the page passes a new object on every render).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [requestKey])

  useEffect(() => {
    if (!done) return
    const timer = window.setTimeout(() => setDone(null), 2500)
    return () => window.clearTimeout(timer)
  }, [done])

  const freshInlineLink = useCallback(async (): Promise<ResumeLink> => {
    const known = [refreshed.current, shownLink].find(
      (entry) => entry && entry.key.startsWith(linkKey) && Date.now() - entry.at < entry.value.expires_in * 1000 - LINK_MARGIN_MS,
    )
    if (known) return known.value
    const value = await getPanelResumeLink(source, 'inline')
    refreshed.current = { key: linkKey, value, at: Date.now() }
    return value
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [shownLink, linkKey])

  async function run(action: Action, task: () => Promise<string | void>) {
    setBusy(action)
    setFeedback(null)
    try {
      const message = await task()
      if (message) {
        setDone(action)
        setFeedback({ tone: 'success', text: message })
      }
    } catch (err) {
      setFeedback({ tone: 'error', text: err instanceof Error ? err.message : 'Não foi possível concluir. Tente de novo.' })
    } finally {
      setBusy(null)
    }
  }

  function pickFile() {
    setConfirming(null)
    setFeedback(null)
    inputRef.current?.click()
  }

  function startReplace() {
    // The team may replace a file the candidate sent, after confirming.
    if (file && !file.uploaded_by_team) setConfirming('replace')
    else pickFile()
  }

  function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0]
    event.target.value = '' // the same file chosen again still triggers a change
    if (!chosen) return
    const problem = resumeFileError(chosen)
    if (problem) {
      setFeedback({ tone: 'error', text: problem })
      return
    }
    const replacing = Boolean(file)
    void run('upload', async () => {
      onChange(await uploadPanelResume(source, chosen))
      return replacing ? 'Currículo trocado. O arquivo anterior foi apagado.' : 'Currículo anexado.'
    })
  }

  function handleRemove() {
    setConfirming(null)
    void run('remove', async () => {
      await removePanelResume(source)
      onChange(null)
      return 'Arquivo removido.'
    })
  }

  const busyAny = busy !== null
  const fileInput = (
    <input
      ref={inputRef}
      type="file"
      accept={RESUME_ACCEPT}
      className="sr-only"
      tabIndex={-1}
      aria-label={`Escolher arquivo do currículo de ${candidateName}`}
      onChange={handleFile}
    />
  )
  const feedbackLine = feedback ? (
    <p
      role={feedback.tone === 'error' ? 'alert' : 'status'}
      className={`text-sm font-semibold ${feedback.tone === 'error' ? 'text-red-700' : 'text-emerald-700'}`}
    >
      {feedback.text}
    </p>
  ) : null

  if (!file) {
    return (
      <PanelCard title="Currículo" className={`@container ${className}`}>
        <div className="grid gap-3 px-5 pb-5">
          <div className="grid place-items-center gap-2 rounded-xl border border-dashed border-[#d9d0c1] bg-[#faf8f4] px-4 py-8 text-center">
            <PanelIcon name="file" className="h-8 w-8 text-ink-400" />
            <p className="text-sm font-semibold text-ink-800">Sem currículo em arquivo.</p>
            {canEdit ? (
              <>
                <p className="text-xs text-ink-600">{RESUME_FORMATS_TEXT}. Fica registrado quem anexou.</p>
                <button type="button" className={`${navyButton} mt-1`} disabled={busyAny} onClick={pickFile}>
                  <PanelIcon name={done === 'upload' ? 'check' : 'upload'} className="h-4 w-4" />
                  {busy === 'upload' ? 'Enviando…' : 'Anexar currículo'}
                </button>
              </>
            ) : null}
            {feedbackLine}
          </div>
          {fileInput}
        </div>
      </PanelCard>
    )
  }

  const fullscreen = () =>
    void run('fullscreen', async () => {
      openResumeInNewTab(await freshInlineLink())
    })
  const download = () =>
    void run('download', async () => {
      openResumeLink(await getPanelResumeLink(source, 'download'))
    })

  let viewer
  if (showsInPage) {
    viewer = (
      <div className={`overflow-hidden rounded-xl border border-[#e7e1d6] bg-[#f4f1ea] ${isImage && !wide ? 'min-h-40' : viewerClassName}`}>
        {shownLink ? (
          isPdf ? (
            <iframe key={shownLink.value.url} src={`${shownLink.value.url}${PDF_VIEW}`} title={`Currículo de ${candidateName}`} className="h-full w-full bg-white" />
          ) : (
            <img
              key={shownLink.value.url}
              src={shownLink.value.url}
              alt={`Currículo de ${candidateName}`}
              // Phones: the photo at its own height (no empty bands); computers: it fits the viewer area.
              className={wide ? 'h-full w-full object-contain' : 'block h-auto w-full'}
              // An expired link (page left open): ask a new one once.
              onError={() => {
                if (Date.now() - shownLink.at > LINK_MARGIN_MS) setRetry((value) => value + 1)
                else setLinkError({ key: requestKey, text: 'Não foi possível mostrar a imagem.' })
              }}
            />
          )
        ) : shownError ? (
          <div role="alert" className="grid h-full place-items-center gap-2 p-6 text-center">
            <p className="text-sm font-semibold text-red-700">{shownError}</p>
            <button type="button" className={actionButton} onClick={() => setRetry((value) => value + 1)}>
              Tentar de novo
            </button>
          </div>
        ) : (
          <p className="grid h-full place-items-center text-sm text-ink-600">Abrindo o currículo…</p>
        )}
      </div>
    )
  } else {
    // PDF on phones, and Word files: a card (Word never opens in the page; PDF opens in the phone's own viewer).
    viewer = (
      <div className="grid gap-3 rounded-xl border border-[#e7e1d6] bg-[#faf8f4] p-4 grid-cols-[auto_minmax(0,1fr)] items-center">
        <span className="grid h-12 w-12 place-items-center rounded-lg bg-white text-ink-700 ring-1 ring-[#e7e1d6]">
          <PanelIcon name="file" className="h-6 w-6" />
        </span>
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-ink-950" title={file.name}>{file.name}</p>
          <p className="text-xs text-ink-600">
            {isPdf ? 'O PDF abre no visualizador do aparelho.' : 'Arquivos Word não abrem na tela. Baixe para ver.'}
          </p>
        </div>
        <div className="col-span-2 flex flex-wrap gap-2">
          {isPdf ? (
            <button type="button" className={navyButton} disabled={busyAny} onClick={fullscreen}>
              <PanelIcon name="expand" className="h-4 w-4" />
              {busy === 'fullscreen' ? 'Abrindo…' : 'Abrir em tela cheia'}
            </button>
          ) : (
            <button type="button" className={navyButton} disabled={busyAny} onClick={download}>
              <PanelIcon name="download" className="h-4 w-4" />
              {busy === 'download' ? 'Baixando…' : 'Baixar'}
            </button>
          )}
        </div>
      </div>
    )
  }

  return (
    <PanelCard title="Currículo" className={`@container ${className}`}>
      <div className="flex min-h-0 flex-1 flex-col gap-3 px-5 pb-5">
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
          <p className="min-w-0 text-xs text-ink-600">
            <span className="block truncate text-sm font-semibold text-ink-950" title={file.name}>{file.name}</span>
            {resumeTypeLabel(file.type)} · {formatFileSize(file.size)} · {resumeOrigin(file)}
          </p>
          <div className="flex flex-wrap gap-2">
            {showsInPage ? (
              <button type="button" className={actionButton} disabled={busyAny} onClick={fullscreen} aria-label="Abrir em tela cheia" title="Abrir em tela cheia">
                <PanelIcon name="expand" className="h-4 w-4" />
                <span className="hidden @lg:inline">{busy === 'fullscreen' ? 'Abrindo…' : 'Tela cheia'}</span>
              </button>
            ) : null}
            {showsInPage || isPdf ? (
              <button type="button" className={actionButton} disabled={busyAny} onClick={download} aria-label="Baixar" title="Baixar">
                <PanelIcon name="download" className="h-4 w-4" />
                <span className="hidden @lg:inline">{busy === 'download' ? 'Baixando…' : 'Baixar'}</span>
              </button>
            ) : null}
            {canEdit ? (
              <>
                <button type="button" className={actionButton} disabled={busyAny} onClick={startReplace}>
                  <PanelIcon name={done === 'upload' ? 'check' : 'upload'} className="h-4 w-4" />
                  {busy === 'upload' ? 'Enviando…' : done === 'upload' ? 'Trocado ✓' : 'Trocar'}
                </button>
                <button type="button" className={dangerButton} disabled={busyAny} onClick={() => setConfirming('remove')} aria-label="Remover" title="Remover">
                  <PanelIcon name="trash" className="h-4 w-4" />
                  <span className="hidden @lg:inline">{busy === 'remove' ? 'Removendo…' : 'Remover'}</span>
                </button>
              </>
            ) : null}
          </div>
        </div>

        {confirming ? (
          <div role="alertdialog" aria-label={confirming === 'replace' ? 'Substituir o currículo' : 'Remover o currículo'} className="grid gap-2 rounded-xl border border-amber-200 bg-amber-50 p-3 sm:flex sm:items-center sm:justify-between">
            <p className="text-sm font-semibold text-amber-900">
              {confirming === 'replace'
                ? 'Este currículo foi enviado pelo candidato. Substituir?'
                : `Remover o arquivo do currículo de ${candidateName}?${file.uploaded_by_team ? '' : ' Foi enviado pelo candidato.'} Não dá para desfazer.`}
            </p>
            <div className="flex shrink-0 gap-2">
              <button type="button" className={actionButton} onClick={() => setConfirming(null)}>
                Cancelar
              </button>
              {confirming === 'replace' ? (
                <button type="button" className={navySmallButton} onClick={pickFile} autoFocus>
                  Substituir
                </button>
              ) : (
                <button type="button" className={dangerSolidButton} onClick={handleRemove} autoFocus>
                  Remover
                </button>
              )}
            </div>
          </div>
        ) : null}
        {feedbackLine}
        {viewer}
        {fileInput}
      </div>
    </PanelCard>
  )
}
