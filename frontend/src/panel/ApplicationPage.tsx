import type { FormEvent, ReactNode } from 'react'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router-dom'
import { BrandButton } from '../components/brand/BrandButton'
import { BrandNotice } from '../components/brand/BrandNotice'
import { brandInput } from '../components/brand/styles'
import { MoveStageDialog } from '../components/recruiter/MoveStageDialog'
import { StageBadge } from '../components/recruiter/StageBadge'
import { useFeatures } from '../hooks/useFeatures'
import { formatPhone } from '../services/adminForms'
import { moveResultNote } from '../services/hireDefaults'
import { NOTE_KIND_OPTIONS, formatDateTime, formatDaysAgo, formatScreeningStatus, whatsappLink, type NoteKind } from '../services/pipelineFormat'
import { addApplicationNote, getApplicationDetail } from '../services/pipelineService'
import type { ApplicationDetail } from '../types/pipeline'
import { AboutJob } from './AboutJob'
import { AISummaryCard } from './AISummaryCard'
import { ClientResumeCard } from './ClientResumeCard'
import { OpinionCard } from './OpinionCard'
import { getPanelJob } from './panelApi'
import { PANEL_BASE } from './panelFormat'
import { CandidateLinks, PanelIcon } from './PanelUi'
import { panelButton, panelFocus } from './panelStyles'
import { ResumePanel } from './ResumePanel'
import type { PanelJobDetail } from './types'

const ROLE_LABELS: Record<string, string> = {
  system: 'Sistema',
  admin: 'Admin',
  recruiter: 'Recrutador',
  // Old company portal decisions stay in the history.
  company: 'Empresa cliente',
  client_link: 'Cliente, pelo link de apresentação',
}

type Tab = 'candidato' | 'curriculo' | 'vaga'
const TABS: Array<[Tab, string]> = [
  ['candidato', 'Candidato'],
  ['curriculo', 'Currículo'],
  ['vaga', 'Vaga'],
]

// Columns that scroll on their own when the window is tall enough (fit:), and with the page otherwise.
const column = 'flex-col gap-3 fit:min-h-0 fit:overflow-y-auto fit:pr-1 [scrollbar-width:thin]'
const contactButton = `inline-flex min-h-9 items-center rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-ink-800 transition hover:border-gold-500 ${panelFocus}`
const whatsappButton = `inline-flex min-h-11 items-center justify-center rounded-lg border border-emerald-300 bg-white px-4 text-sm font-semibold text-emerald-800 transition hover:bg-emerald-50 ${panelFocus}`
const factLabel = 'text-xs font-semibold uppercase tracking-[0.12em] text-ink-400'

function Section({ title, children, action }: { title: string; children: ReactNode; action?: ReactNode }) {
  return (
    <section className="grid gap-3 rounded-2xl border border-[#e7e1d6] bg-white p-4">
      <header className="flex items-center justify-between gap-2">
        <h2 className="font-display text-base font-bold text-ink-950">{title}</h2>
        {action}
      </header>
      {children}
    </section>
  )
}

// One application, to work on without changing screens:
// - 1440 px and wider: candidate and actions | résumé | "Sobre a vaga", each column scrolling on its own;
// - 1024 to 1439 px: candidate and actions | résumé, with "Sobre a vaga" in a side panel;
// - phones and tablets: tabs Candidato / Currículo / Vaga and a bar with "Mover etapa" and WhatsApp at the bottom.
export function ApplicationPage() {
  const { applicationId = '' } = useParams()
  const [detail, setDetail] = useState<ApplicationDetail | null>(null)
  const [job, setJob] = useState<PanelJobDetail | null>(null)
  const [error, setError] = useState('')
  const [reloadKey, setReloadKey] = useState(0)
  const [isMoving, setIsMoving] = useState(false)
  const [flash, setFlash] = useState('')
  const [noteText, setNoteText] = useState('')
  const [noteKind, setNoteKind] = useState<NoteKind>('anotacao')
  const [noteError, setNoteError] = useState('')
  const [isSavingNote, setIsSavingNote] = useState(false)
  const [tab, setTab] = useState<Tab>('candidato')
  const [aboutOpen, setAboutOpen] = useState(false)
  // ?parecer=1 (from "Mover para…" on the job board): open the opinion form right away.
  const [searchParams] = useSearchParams()
  const [editingOpinion, setEditingOpinion] = useState(searchParams.get('parecer') === '1')
  const { screening: screeningOn, resume_upload: resumeUploadOn } = useFeatures()

  useEffect(() => {
    let active = true
    getApplicationDetail(Number(applicationId))
      .then((response) => {
        if (!active) return
        setDetail(response)
        // "Sobre a vaga": the job's data next to the candidate (same access rule as the application).
        return getPanelJob(response.job_id).then((data) => {
          if (active) setJob(data)
        })
      })
      .catch((err: unknown) => {
        if (active) setError(err instanceof Error ? err.message : 'Não foi possível carregar a candidatura.')
      })
    return () => {
      active = false
    }
  }, [applicationId, reloadKey])

  useEffect(() => {
    if (!aboutOpen) return
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setAboutOpen(false)
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [aboutOpen])

  async function handleAddNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!detail) return
    setNoteError('')
    setIsSavingNote(true)
    try {
      const note = await addApplicationNote(detail.id, noteText, noteKind)
      setDetail({ ...detail, notes: [note, ...detail.notes] })
      setNoteText('')
    } catch (err) {
      setNoteError(err instanceof Error ? err.message : 'Não foi possível salvar a nota.')
    } finally {
      setIsSavingNote(false)
    }
  }

  if (error) return <BrandNotice tone="error">{error}</BrandNotice>
  if (!detail) return <p className="text-sm text-ink-600">Carregando candidatura...</p>

  const { candidate, screening } = detail
  const whatsapp = whatsappLink(candidate.phone)
  const canMove = detail.allowed_next_stages.length > 0
  const shownOn = (name: Tab) => (tab === name ? 'flex' : 'hidden lg:flex')
  const about = job ? <AboutJob job={job} /> : <p className="text-sm text-ink-600">Carregando a vaga…</p>
  const facts: Array<[string, ReactNode]> = [
    ['Telefone', candidate.phone ? formatPhone(candidate.phone) : 'Não informado'],
    ['E-mail', <span className="break-all">{candidate.email || 'Não informado'}</span>],
    ['Cidade', [candidate.city, candidate.neighborhood].filter(Boolean).join(' · ') || 'Não informada'],
  ]
  if (candidate.desired_role) facts.push(['Cargo desejado', candidate.desired_role])
  if (candidate.experience_years !== null) facts.push(['Experiência', `${candidate.experience_years} anos`])

  return (
    <div className="flex flex-col gap-3 pb-24 lg:pb-0 fit:h-full fit:min-h-0">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="min-w-0">
          <nav aria-label="Caminho" className="text-sm text-ink-600">
            <Link to={`${PANEL_BASE}/vagas/${detail.job_id}`} className={`font-semibold text-gold-800 hover:text-ink-950 ${panelFocus}`}>
              ← {detail.job_title}
            </Link>
          </nav>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <h1 className="font-display text-2xl font-bold tracking-[-0.02em] text-ink-950">{candidate.name}</h1>
            <StageBadge stage={detail.stage} label={detail.stage_label} />
          </div>
          <p className="mt-0.5 text-sm text-ink-600">
            {detail.company_name} · candidatura {formatDaysAgo(detail.created_at)} · na etapa atual {formatDaysAgo(detail.stage_updated_at)}
          </p>
        </div>
        <div className="hidden flex-wrap gap-2 lg:flex">
          <button type="button" className={`${panelButton.outline} wide:hidden`} onClick={() => setAboutOpen(true)} aria-expanded={aboutOpen}>
            Sobre a vaga
          </button>
          {canMove ? (
            <button type="button" className={panelButton.navy} onClick={() => setIsMoving(true)}>
              Mover para…
            </button>
          ) : (
            <p className="self-center text-sm text-ink-600">Esta candidatura está encerrada.</p>
          )}
        </div>
      </header>

      {detail.possible_duplicate ? (
        <BrandNotice tone="warning">
          <strong>Possível duplicado:</strong> outra candidatura desta vaga tem o mesmo telefone ou e-mail. Confira antes de
          seguir (nada foi bloqueado).
        </BrandNotice>
      ) : null}
      {flash ? <BrandNotice tone="success">{flash}</BrandNotice> : null}

      <div role="tablist" aria-label="Partes da candidatura" className="grid grid-cols-3 gap-1 rounded-xl border border-[#e7e1d6] bg-white p-1 lg:hidden">
        {TABS.map(([value, label]) => (
          <button
            key={value}
            type="button"
            role="tab"
            aria-selected={tab === value}
            onClick={() => setTab(value)}
            className={`min-h-10 rounded-lg text-sm font-semibold transition ${panelFocus} ${tab === value ? 'bg-ink-950 text-white' : 'text-ink-700 hover:bg-[#f6f3ee]'}`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="grid gap-3 lg:grid-cols-[20rem_minmax(0,1fr)] wide:grid-cols-[20rem_minmax(0,1fr)_19rem] fit:min-h-0 fit:flex-1">
        {/* Candidate and actions. */}
        <div className={`${column} ${shownOn('candidato')}`}>
          <Section title="Candidato">
            <div className="flex flex-wrap gap-2">
              {candidate.phone ? (
                <a href={`tel:${candidate.phone}`} className={contactButton}>
                  Ligar
                </a>
              ) : null}
              {whatsapp ? (
                <a href={whatsapp} target="_blank" rel="noopener noreferrer" className={contactButton}>
                  WhatsApp
                </a>
              ) : null}
              {candidate.email ? (
                <a href={`mailto:${candidate.email}`} className={contactButton}>
                  E-mail
                </a>
              ) : null}
            </div>
            <dl className="grid gap-2 text-sm">
              {facts.map(([label, value]) => (
                <div key={label}>
                  <dt className={factLabel}>{label}</dt>
                  <dd className="mt-0.5 font-semibold text-ink-950">{value}</dd>
                </div>
              ))}
              {candidate.skills ? (
                <div>
                  <dt className={factLabel}>Habilidades</dt>
                  <dd className="mt-0.5 whitespace-pre-line text-ink-800">{candidate.skills}</dd>
                </div>
              ) : null}
            </dl>
            <CandidateLinks candidate={candidate} />
            {!candidate.has_account ? <p className="text-xs text-ink-600">Candidatura feita pelo site, sem conta.</p> : null}
          </Section>

          {detail.opinion.opinion || detail.opinion.can_edit ? (
            <OpinionCard
              applicationId={detail.id}
              state={detail.opinion}
              profileSalary={candidate.salary_expectation}
              editing={editingOpinion}
              onEditingChange={setEditingOpinion}
              onSaved={(opinion) => {
                setDetail({ ...detail, opinion })
                // The AI summary depends on the opinion (can it be generated, did it change after approval).
                setReloadKey((key) => key + 1)
              }}
            />
          ) : null}

          {detail.opinion.opinion || detail.opinion.can_edit || detail.ai_summary.current ? (
            <AISummaryCard applicationId={detail.id} state={detail.ai_summary} onChange={(aiSummary) => setDetail({ ...detail, ai_summary: aiSummary })} />
          ) : null}

          {detail.opinion.opinion || detail.opinion.can_edit || detail.client_resume.current ? (
            <ClientResumeCard
              applicationId={detail.id}
              state={detail.client_resume}
              onChange={(clientResume) => setDetail({ ...detail, client_resume: clientResume })}
              candidateName={candidate.name}
              originalFile={candidate.resume_file}
              aiResume={detail.ai_resume}
              onAIResumeChange={(aiResume) => setDetail((previous) => (previous ? { ...previous, ai_resume: aiResume } : previous))}
              onAIResumeApproved={() => setReloadKey((key) => key + 1)}
            />
          ) : null}

          {/* Screening answers only while SCREENING_QUESTIONS_ENABLED is on (they stay in the database). */}
          {screeningOn ? (
            <div>
              <Section title="Triagem">
                <p className="text-sm font-semibold text-ink-950">
                  {formatScreeningStatus(screening.status)}
                  {screening.score !== null && (screening.status === 'QUALIFIED' || screening.status === 'NOT_MATCHED') ? ` · ${screening.score}% das regras atendidas` : ''}
                </p>
                {screening.summary ? <p className="text-sm text-ink-600">{screening.summary}</p> : null}
                {screening.answers.length ? (
                  <dl className="grid gap-2 text-sm">
                    {screening.answers.map((item) => (
                      <div key={item.question} className="rounded-lg bg-[#faf8f4] px-3 py-2">
                        <dt className="text-ink-600">{item.question}</dt>
                        <dd className="font-semibold text-ink-950">{item.answer || '—'}</dd>
                      </div>
                    ))}
                  </dl>
                ) : (
                  <p className="text-sm text-ink-600">Sem respostas de triagem.</p>
                )}
              </Section>
            </div>
          ) : null}

          <Section title="Notas internas">
            <p className="text-xs text-ink-600">Só a equipe AK Talent vê estas notas. A empresa e o candidato não têm acesso.</p>
            <form onSubmit={(event) => void handleAddNote(event)} className="grid gap-2">
              <label htmlFor="note" className="sr-only">
                Nova nota
              </label>
              <select aria-label="Tipo da anotação" value={noteKind} onChange={(event) => setNoteKind(event.target.value as NoteKind)} className={brandInput}>
                {NOTE_KIND_OPTIONS.map((option) => (
                  <option key={option.value} value={option.value}>
                    {option.label}
                  </option>
                ))}
              </select>
              <textarea
                id="note"
                className={`${brandInput} min-h-20 py-3`}
                placeholder="Ex.: Ligar amanhã às 10h para combinar a entrevista."
                value={noteText}
                maxLength={2000}
                onChange={(event) => setNoteText(event.target.value)}
              />
              {noteError ? <BrandNotice tone="error">{noteError}</BrandNotice> : null}
              <BrandButton type="submit" variant="secondary" isLoading={isSavingNote} className="sm:w-fit">
                Salvar nota
              </BrandButton>
            </form>
            {detail.notes.length ? (
              <ul className="grid gap-2">
                {detail.notes.map((note) => (
                  <li key={note.id} className="rounded-lg bg-[#faf8f4] px-3 py-2 text-sm">
                    {note.kind_label ? <span className="mb-1 inline-flex rounded-full bg-white px-2 py-0.5 text-xs font-semibold text-ink-700">{note.kind_label}</span> : null}
                    <p className="whitespace-pre-line text-ink-900">{note.body}</p>
                    <p className="mt-1 text-xs text-ink-600">
                      {note.author_name ?? 'Equipe AK'} · {formatDateTime(note.created_at)}
                    </p>
                  </li>
                ))}
              </ul>
            ) : null}
          </Section>

          <Section title="Histórico">
            <ol className="grid gap-3">
              {[...detail.history].reverse().map((entry, index) => (
                <li key={`${entry.created_at}-${index}`} className="border-l-2 border-[#e7e1d6] pl-3 text-sm">
                  <p className="font-semibold text-ink-950">
                    {entry.from_stage_label ? `${entry.from_stage_label} → ` : ''}
                    {entry.to_stage_label}
                  </p>
                  <p className="text-ink-600">
                    {formatDateTime(entry.created_at)} · {entry.changed_by_name ?? ROLE_LABELS[entry.changed_by_role] ?? entry.changed_by_role}
                    {entry.changed_by_name && entry.changed_by_role !== 'system' ? ` (${ROLE_LABELS[entry.changed_by_role] ?? entry.changed_by_role})` : ''}
                  </p>
                  {entry.note ? <p className="mt-1 text-ink-800">“{entry.note}”</p> : null}
                </li>
              ))}
            </ol>
          </Section>
        </div>

        {/* The file shown in the page (PDF, photo) or "Baixar" (Word); the team can attach, replace and remove it.
            On 1024 to 1279 px (page scrolling) it stays in view while the left column scrolls. */}
        <div className={`flex-col lg:sticky lg:top-20 lg:self-start fit:static fit:min-h-0 fit:self-stretch ${shownOn('curriculo')}`}>
          <ResumePanel
            file={candidate.resume_file}
            source={{ kind: 'application', id: detail.id }}
            candidateName={candidate.name}
            canEdit={resumeUploadOn}
            onChange={(file) => setDetail({ ...detail, candidate: { ...candidate, resume_file: file } })}
            className="fit:flex-1"
            viewerClassName="h-[72vh] min-h-[26rem] lg:h-[calc(100svh-15rem)] fit:h-auto fit:min-h-0 fit:flex-1"
          />
        </div>

        {/* "Sobre a vaga": its own column from 1440 px, a tab on phones, a side panel in between. */}
        <div className={`${column} ${tab === 'vaga' ? 'flex' : 'hidden'} lg:hidden wide:flex`}>
          <Section title="Sobre a vaga">{about}</Section>
        </div>
      </div>

      {aboutOpen ? (
        <div className="fixed inset-0 z-40 hidden justify-end bg-ink-950/30 lg:flex wide:hidden" onClick={() => setAboutOpen(false)}>
          <aside
            role="dialog"
            aria-modal="true"
            aria-label="Sobre a vaga"
            className="flex h-full w-[24rem] max-w-[90vw] flex-col gap-3 overflow-y-auto bg-[#f6f3ee] p-4 shadow-2xl"
            onClick={(event) => event.stopPropagation()}
          >
            <div className="flex justify-end">
              <button type="button" aria-label="Fechar" className={`grid h-10 w-10 place-items-center rounded-lg border border-slate-200 bg-white ${panelFocus}`} onClick={() => setAboutOpen(false)} autoFocus>
                <PanelIcon name="close" />
              </button>
            </div>
            <Section title="Sobre a vaga">{about}</Section>
          </aside>
        </div>
      ) : null}

      {/* Phones and tablets: the two most used actions always at hand. */}
      <div className="fixed inset-x-0 bottom-0 z-30 flex gap-2 border-t border-[#e7e1d6] bg-white/95 px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))] backdrop-blur lg:hidden">
        <button type="button" className={`${panelButton.navy} flex-1`} disabled={!canMove} onClick={() => setIsMoving(true)}>
          {canMove ? 'Mover etapa' : 'Candidatura encerrada'}
        </button>
        {whatsapp ? (
          <a href={whatsapp} target="_blank" rel="noopener noreferrer" className={whatsappButton}>
            WhatsApp
          </a>
        ) : null}
      </div>

      {isMoving ? (
        <MoveStageDialog
          applicationId={detail.id}
          candidateName={candidate.name}
          currentLabel={detail.stage_label}
          currentStage={detail.stage}
          companyName={detail.company_name}
          options={detail.allowed_next_stages}
          otherActiveCount={detail.other_active_count}
          openings={detail.job_openings}
          opinion={detail.opinion}
          onWriteOpinion={() => {
            setIsMoving(false)
            setTab('candidato')
            setEditingOpinion(true)
          }}
          onClose={() => setIsMoving(false)}
          onMoved={(response) => {
            setFlash(
              `Movido para "${response.stage_label}".` +
                moveResultNote(response.closed_others_count, response.job_closed),
            )
            setIsMoving(false)
            setReloadKey((key) => key + 1)
          }}
        />
      ) : null}
    </div>
  )
}
