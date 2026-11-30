import type { ReactNode } from 'react'
import { useEffect, useRef, useState } from 'react'
import { brandInput } from '../components/brand/styles'
import { SaveButton } from '../components/ui'
import { useSaveState } from '../hooks/useSaveState'
import { approveAIResume, editAIResume, previewAIResume } from '../services/aiResumeService'
import { EMPTY_EDUCATION, EMPTY_EXPERIENCE, EMPTY_LANGUAGE, SOURCE_LABELS, fromDraft, pagesWarning, toDraft, type ResumeDraft } from '../services/aiResumeFormat'
import { formatDateTime } from '../services/pipelineFormat'
import type { AIResumeState } from '../types/pipeline'
import type { ResumeFile } from '../types/user'
import { PanelIcon } from './PanelUi'
import { panelButton, panelFocus } from './panelStyles'
import { ResumePanel } from './ResumePanel'

interface AIResumeReviewProps {
  applicationId: number
  candidateName: string
  originalFile: ResumeFile | null | undefined
  state: AIResumeState
  onChange: (state: AIResumeState) => void
  /** After approving: the client's résumé changed (the page reloads the application). */
  onApproved: () => void
  onClose: () => void
}

type Tab = 'original' | 'editar' | 'pdf'
const field = `${brandInput} h-10 text-sm`
const area = `${brandInput} py-2 text-sm leading-6`

function Block({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="grid gap-2.5 rounded-xl border border-[#e7e1d6] bg-white p-3 sm:p-4">
      <header className="flex items-center justify-between gap-2">
        <h3 className="text-xs font-bold uppercase tracking-[0.12em] text-gold-800">{title}</h3>
        {action}
      </header>
      {children}
    </section>
  )
}

function RemoveButton({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button type="button" aria-label={label} title={label} onClick={onClick} className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-slate-200 text-ink-600 hover:border-red-300 hover:text-red-700 ${panelFocus}`}>
      <PanelIcon name="close" />
    </button>
  )
}

// Review of the "versão AK Talent": the original next to the editable version and the real PDF. Approving checks the
// text for contact data, renders the PDF and makes it the résumé the client sees.
export function AIResumeReview({ applicationId, candidateName, originalFile, state, onChange, onApproved, onClose }: AIResumeReviewProps) {
  const current = state.current
  const [draft, setDraft] = useState<ResumeDraft>(() => toDraft(current?.content ?? { summary: '', experiences: [], education: [], courses: [], skills: [], languages: [] }))
  const [dirty, setDirty] = useState(false)
  const [tab, setTab] = useState<Tab>('editar')
  const [desktopPane, setDesktopPane] = useState<'editar' | 'pdf'>('editar')
  const [preview, setPreview] = useState<{ url: string; pages: number } | null>(null)
  const [previewError, setPreviewError] = useState('')
  const [previewing, setPreviewing] = useState(false)
  const save = useSaveState()
  const approve = useSaveState()
  const previewUrl = useRef<string | null>(null)

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    document.body.style.overflow = 'hidden'
    return () => {
      document.removeEventListener('keydown', onKey)
      document.body.style.overflow = ''
      if (previewUrl.current) URL.revokeObjectURL(previewUrl.current)
    }
  }, [onClose])

  function change(next: ResumeDraft) {
    setDraft(next)
    setDirty(true)
    if (save.error) save.clearError()
  }

  async function loadPreview() {
    setPreviewing(true)
    setPreviewError('')
    try {
      const result = await previewAIResume(applicationId, fromDraft(draft))
      if (previewUrl.current) URL.revokeObjectURL(previewUrl.current)
      previewUrl.current = result.url
      setPreview(result)
    } catch (err) {
      setPreviewError(err instanceof Error ? err.message : 'Não foi possível montar o PDF.')
    } finally {
      setPreviewing(false)
    }
  }

  function showPdf(target: 'mobile' | 'desktop') {
    if (target === 'mobile') setTab('pdf')
    else setDesktopPane('pdf')
    void loadPreview()
  }

  async function saveDraft(): Promise<AIResumeState | null> {
    if (!current) return null
    let saved: AIResumeState | null = null
    const ok = await save.run(async () => {
      saved = await editAIResume(applicationId, fromDraft(draft), current.version)
      onChange(saved)
      setDirty(false)
    }, 'Não foi possível salvar a versão.')
    return ok ? saved : null
  }

  async function approveVersion() {
    if (!current) return
    let base = state
    if (dirty || current.status !== 'draft') {
      const saved = await saveDraft()
      if (!saved) return
      base = saved
    }
    const version = base.current?.version
    if (!version) return
    const ok = await approve.run(async () => onChange(await approveAIResume(applicationId, version)), 'Não foi possível aprovar.')
    if (ok) onApproved()
  }

  const contacts = current?.contacts_found ?? []
  const pages = preview?.pages ?? current?.page_count ?? null
  const tooLong = pagesWarning(pages, state.max_pages)
  const isApproved = current?.status === 'approved' && !dirty

  const editor = (
    <div className="grid gap-3">
      <Block title="Resumo profissional">
        <textarea aria-label="Resumo profissional" className={`${area} min-h-24`} value={draft.summary} maxLength={1500} onChange={(event) => change({ ...draft, summary: event.target.value })} />
      </Block>

      <Block
        title={`Experiência profissional (${draft.experiences.length})`}
        action={
          <button type="button" className={panelButton.link} onClick={() => change({ ...draft, experiences: [...draft.experiences, { ...EMPTY_EXPERIENCE }] })}>
            + Adicionar
          </button>
        }
      >
        {draft.experiences.map((item, index) => {
          const update = (patch: Partial<typeof item>) => change({ ...draft, experiences: draft.experiences.map((other, i) => (i === index ? { ...other, ...patch } : other)) })
          return (
            <div key={index} className="grid gap-2 rounded-lg bg-[#faf8f4] p-2.5">
              <div className="flex gap-2">
                <input aria-label={`Cargo ${index + 1}`} placeholder="Cargo" className={`${field} min-w-0 flex-1 font-semibold`} value={item.role} onChange={(event) => update({ role: event.target.value })} />
                <RemoveButton label={`Remover experiência ${index + 1}`} onClick={() => change({ ...draft, experiences: draft.experiences.filter((_, i) => i !== index) })} />
              </div>
              <div className="grid gap-2 sm:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
                <input aria-label={`Empresa ${index + 1}`} placeholder="Empresa" className={field} value={item.company} onChange={(event) => update({ company: event.target.value })} />
                <input aria-label={`Período ${index + 1}`} placeholder="Período (ex.: 2021 – 2025)" className={field} value={item.period} onChange={(event) => update({ period: event.target.value })} />
              </div>
              <textarea
                aria-label={`Atividades ${index + 1}`}
                placeholder="Atividades, uma por linha"
                className={`${area} min-h-20`}
                value={item.highlights}
                onChange={(event) => update({ highlights: event.target.value })}
              />
            </div>
          )
        })}
      </Block>

      <Block
        title="Formação"
        action={
          <button type="button" className={panelButton.link} onClick={() => change({ ...draft, education: [...draft.education, { ...EMPTY_EDUCATION }] })}>
            + Adicionar
          </button>
        }
      >
        {draft.education.map((item, index) => {
          const update = (patch: Partial<typeof item>) => change({ ...draft, education: draft.education.map((other, i) => (i === index ? { ...other, ...patch } : other)) })
          return (
            <div key={index} className="flex gap-2">
              <div className="grid min-w-0 flex-1 gap-2 sm:grid-cols-[minmax(0,1.3fr)_minmax(0,1fr)_7rem]">
                <input aria-label={`Curso ${index + 1}`} placeholder="Curso" className={field} value={item.course} onChange={(event) => update({ course: event.target.value })} />
                <input aria-label={`Instituição ${index + 1}`} placeholder="Instituição" className={field} value={item.institution} onChange={(event) => update({ institution: event.target.value })} />
                <input aria-label={`Ano ${index + 1}`} placeholder="Ano" className={field} value={item.period} onChange={(event) => update({ period: event.target.value })} />
              </div>
              <RemoveButton label={`Remover formação ${index + 1}`} onClick={() => change({ ...draft, education: draft.education.filter((_, i) => i !== index) })} />
            </div>
          )
        })}
      </Block>

      <div className="grid gap-3 xl:grid-cols-2">
        <Block title="Cursos e certificações">
          <textarea aria-label="Cursos, um por linha" placeholder="Um por linha" className={`${area} min-h-24`} value={draft.courses} onChange={(event) => change({ ...draft, courses: event.target.value })} />
        </Block>
        <Block title="Habilidades">
          <textarea aria-label="Habilidades, uma por linha" placeholder="Uma por linha" className={`${area} min-h-24`} value={draft.skills} onChange={(event) => change({ ...draft, skills: event.target.value })} />
        </Block>
      </div>

      <Block
        title="Idiomas"
        action={
          <button type="button" className={panelButton.link} onClick={() => change({ ...draft, languages: [...draft.languages, { ...EMPTY_LANGUAGE }] })}>
            + Adicionar
          </button>
        }
      >
        {draft.languages.length ? null : <p className="text-sm text-ink-600">Nenhum idioma no currículo.</p>}
        {draft.languages.map((item, index) => {
          const update = (patch: Partial<typeof item>) => change({ ...draft, languages: draft.languages.map((other, i) => (i === index ? { ...other, ...patch } : other)) })
          return (
            <div key={index} className="flex gap-2">
              <input aria-label={`Idioma ${index + 1}`} placeholder="Idioma" className={`${field} min-w-0 flex-1`} value={item.language} onChange={(event) => update({ language: event.target.value })} />
              <input aria-label={`Nível ${index + 1}`} placeholder="Nível" className={`${field} min-w-0 flex-1`} value={item.level} onChange={(event) => update({ level: event.target.value })} />
              <RemoveButton label={`Remover idioma ${index + 1}`} onClick={() => change({ ...draft, languages: draft.languages.filter((_, i) => i !== index) })} />
            </div>
          )
        })}
      </Block>
    </div>
  )

  const pdfPane = (
    <div className="flex min-h-0 flex-1 flex-col gap-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-ink-700">{previewing ? 'Montando o PDF…' : preview ? `PDF com ${preview.pages} ${preview.pages === 1 ? 'página' : 'páginas'} (o que ainda não foi salvo também aparece).` : ''}</p>
        <div className="flex gap-2">
          <button type="button" className={panelButton.outline} onClick={() => void loadPreview()} disabled={previewing}>
            Atualizar prévia
          </button>
          {preview ? (
            <a href={preview.url} target="_blank" rel="noopener noreferrer" className={`${panelButton.outline} lg:hidden`}>
              Abrir PDF
            </a>
          ) : null}
        </div>
      </div>
      {previewError ? <p role="alert" className="text-sm font-semibold text-red-700">{previewError}</p> : null}
      {preview ? <iframe title="Prévia do PDF" src={`${preview.url}#navpanes=0&view=FitH`} className="min-h-[60svh] w-full flex-1 rounded-xl border border-[#e7e1d6] bg-white" /> : null}
    </div>
  )

  const original = (
    <ResumePanel
      file={originalFile}
      source={{ kind: 'application', id: applicationId }}
      candidateName={candidateName}
      canEdit={false}
      onChange={() => undefined}
      className="h-full"
      viewerClassName="h-[70svh] lg:h-auto lg:min-h-0 lg:flex-1"
    />
  )

  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-[#f6f3ee]" role="dialog" aria-modal="true" aria-label={`Versão AK Talent de ${candidateName}`}>
      <header className="grid gap-2 border-b border-[#e7e1d6] bg-white px-4 py-3 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="min-w-0">
            <h2 className="font-display text-lg font-bold text-ink-950">Versão AK Talent · {candidateName}</h2>
            {current ? (
              <p className="text-xs text-ink-600">
                Versão {current.version}, {SOURCE_LABELS[current.source] ?? ''} · {current.created_by_name ?? 'Equipe AK'} em {formatDateTime(current.created_at)}
                {current.approved_at ? ` · aprovada por ${current.approved_by_name ?? 'Equipe AK'} em ${formatDateTime(current.approved_at)}` : ''}
              </p>
            ) : null}
          </div>
          <div className="flex flex-wrap items-start gap-2">
            <button type="button" className={panelButton.outline} onClick={onClose}>
              Fechar
            </button>
            <SaveButton type="button" variant="secondary" state={save.state} label="Salvar rascunho" savedLabel="Salvo ✓" disabled={!dirty} onClick={() => void saveDraft()} />
            <SaveButton
              type="button"
              state={approve.state}
              label={isApproved ? 'Aprovada ✓' : 'Aprovar e usar no link'}
              savingLabel="Conferindo e gerando o PDF…"
              savedLabel="Aprovada ✓"
              disabled={isApproved || (contacts.length > 0 && !dirty)}
              onClick={() => void approveVersion()}
            />
          </div>
        </div>
        {save.error || approve.error ? (
          <p role="alert" className="text-sm font-semibold text-red-700">
            {save.error || approve.error}
          </p>
        ) : null}
        {contacts.length ? (
          <p role="alert" className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm font-semibold text-red-800">
            Encontramos possíveis contatos no texto: {contacts.join(', ')}. Retire e salve antes de aprovar.
          </p>
        ) : null}
        {tooLong ? <p className="rounded-lg border border-gold-100 bg-gold-50 px-3 py-2 text-sm text-gold-800">{tooLong}</p> : null}
        <p className="text-xs text-ink-600">Confira com o original: a versão só pode ter o que está no currículo do candidato. Ao aprovar, ela passa a ser o currículo do link do cliente.</p>
      </header>

      {/* Phones and tablets: tabs. */}
      <div role="tablist" aria-label="Partes da revisão" className="mx-4 mt-3 grid grid-cols-3 gap-1 rounded-xl border border-[#e7e1d6] bg-white p-1 lg:hidden">
        {(
          [
            ['original', 'Original'],
            ['editar', 'Versão AK'],
            ['pdf', 'PDF'],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={tab === value}
            onClick={() => (value === 'pdf' ? showPdf('mobile') : setTab(value))}
            className={`min-h-10 rounded-lg text-sm font-semibold ${panelFocus} ${tab === value ? 'bg-ink-950 text-white' : 'text-ink-700'}`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto px-4 py-3 sm:px-6 lg:grid lg:grid-cols-2 lg:gap-4 lg:overflow-hidden lg:py-4">
        <div className={`${tab === 'original' ? 'flex' : 'hidden'} min-h-0 flex-col lg:flex`}>{original}</div>
        <div className={`${tab === 'original' ? 'hidden' : 'flex'} min-h-0 flex-col gap-3 lg:flex lg:overflow-y-auto lg:pr-1`}>
          <div role="tablist" aria-label="Versão AK Talent" className="hidden gap-1 self-start rounded-xl border border-[#e7e1d6] bg-white p-1 lg:flex">
            {(
              [
                ['editar', 'Editar'],
                ['pdf', 'Ver PDF'],
              ] as const
            ).map(([value, label]) => (
              <button
                key={value}
                type="button"
                role="tab"
                aria-selected={desktopPane === value}
                onClick={() => (value === 'pdf' ? showPdf('desktop') : setDesktopPane('editar'))}
                className={`min-h-9 rounded-lg px-4 text-sm font-semibold ${panelFocus} ${desktopPane === value ? 'bg-ink-950 text-white' : 'text-ink-700'}`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className={`${tab === 'editar' ? 'block' : 'hidden'} ${desktopPane === 'editar' ? 'lg:block' : 'lg:hidden'}`}>{editor}</div>
          <div className={`${tab === 'pdf' ? 'flex' : 'hidden'} ${desktopPane === 'pdf' ? 'lg:flex' : 'lg:hidden'} min-h-0 flex-1 flex-col`}>{pdfPane}</div>
        </div>
      </div>
    </div>
  )
}

