import type { ReactNode } from 'react'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import logoImage from '../assets/ak-talent-logo.png'
import { ApiError } from '../services/api'
import { formatDateTime } from '../services/pipelineFormat'
import {
  OTHER_REASON,
  decideOnPresentation,
  decisionProblem,
  getPresentation,
  getPresentationResume,
  type Presentation,
  type PresentationCandidate,
} from '../services/presentationService'
import { PRIVACY_CONTACT_EMAIL } from '../services/privacyPolicy'
import { openResumeInNewTab } from '../services/resumeService'

// Presentation of a job's finalists for the client company: no login, opened from a WhatsApp link.
// Name, approved summary, AK opinion and the résumé chosen by the team; never phone, e-mail or address.
// The client approves or rejects with a reason; the decision is final here (AK changes it in the panel).

const focus = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-gold-600'
const WIDE_SCREEN = '(min-width: 768px) and (hover: hover) and (pointer: fine)'
const PDF_VIEW = '#navpanes=0&view=FitH'

function useNoIndex() {
  useEffect(() => {
    const previousTitle = document.title
    document.title = 'Apresentação de candidatos · AK Talent'
    const meta = document.createElement('meta')
    meta.name = 'robots'
    meta.content = 'noindex, nofollow'
    const referrer = document.createElement('meta')
    referrer.name = 'referrer'
    referrer.content = 'no-referrer'
    document.head.append(meta, referrer)
    return () => {
      document.title = previousTitle
      meta.remove()
      referrer.remove()
    }
  }, [])
}

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-svh bg-[#f6f3ee] text-ink-950">
      <header className="border-b border-[#e7e1d6] bg-white">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <img src={logoImage} alt="AK Talent" width={306} height={146} className="h-10 w-auto" />
          <span className="text-right text-xs font-semibold uppercase tracking-[0.14em] text-gold-800">Apresentação de candidatos</span>
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6 sm:px-6 sm:py-8">{children}</main>
      <footer className="mx-auto max-w-5xl px-4 pb-10 text-xs leading-5 text-ink-600 sm:px-6">
        Link de acesso restrito, enviado pela AK Talent. Não encaminhe: ele dá acesso aos dados dos candidatos. Dúvidas:{' '}
        <a href={`mailto:${PRIVACY_CONTACT_EMAIL}`} className="font-semibold text-ink-800 underline underline-offset-2">
          {PRIVACY_CONTACT_EMAIL}
        </a>
        .
      </footer>
    </div>
  )
}

function StatusBadge({ candidate }: { candidate: PresentationCandidate }) {
  if (candidate.status === 'approved') return <span className="rounded-full bg-emerald-100 px-3 py-1 text-xs font-bold text-emerald-900">Aprovado</span>
  if (candidate.status === 'rejected') return <span className="rounded-full bg-red-100 px-3 py-1 text-xs font-bold text-red-900">Recusado</span>
  return <span className="rounded-full bg-gold-100 px-3 py-1 text-xs font-bold text-gold-800">Aguardando sua decisão</span>
}

function ResumeViewer({ url, type, name, onClose }: { url: string; type: string; name: string; onClose: () => void }) {
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])
  return (
    <div className="fixed inset-0 z-50 flex flex-col bg-ink-950/80 p-3 sm:p-6" role="dialog" aria-modal="true" aria-label={`Currículo de ${name}`} onClick={onClose}>
      <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col overflow-hidden rounded-2xl bg-white" onClick={(event) => event.stopPropagation()}>
        <div className="flex items-center justify-between gap-3 border-b border-slate-200 px-4 py-3">
          <p className="truncate text-sm font-semibold text-ink-900">Currículo · {name}</p>
          <button type="button" onClick={onClose} autoFocus className={`min-h-10 rounded-lg border border-slate-300 px-4 text-sm font-semibold ${focus}`}>
            Fechar
          </button>
        </div>
        {type === 'pdf' ? (
          <iframe title={`Currículo de ${name}`} src={`${url}${PDF_VIEW}`} className="min-h-0 w-full flex-1" />
        ) : (
          <div className="grid min-h-0 flex-1 place-items-center overflow-auto bg-slate-50 p-4">
            <img src={url} alt={`Currículo de ${name}`} className="max-h-full max-w-full object-contain" />
          </div>
        )}
      </div>
    </div>
  )
}

interface CardProps {
  token: string
  candidate: PresentationCandidate
  approveReasons: string[]
  rejectReasons: string[]
  onDecided: (candidate: PresentationCandidate) => void
}

function CandidateCard({ token, candidate, approveReasons, rejectReasons, onDecided }: CardProps) {
  const [deciding, setDeciding] = useState<'approve' | 'reject' | null>(null)
  const [reason, setReason] = useState('')
  const [comment, setComment] = useState('')
  const [error, setError] = useState('')
  const [sending, setSending] = useState(false)
  const [viewer, setViewer] = useState<{ url: string } | null>(null)
  const [opening, setOpening] = useState(false)
  const opinion = candidate.opinion
  const reasons = deciding === 'approve' ? approveReasons : rejectReasons
  const formId = `decisao-${candidate.application_id}`

  function start(decision: 'approve' | 'reject') {
    setDeciding(decision)
    setReason('')
    setComment('')
    setError('')
  }

  async function send() {
    if (!deciding) return
    const problem = decisionProblem(deciding, reason, comment)
    if (problem) {
      setError(problem)
      return
    }
    setSending(true)
    setError('')
    try {
      const updated = await decideOnPresentation(token, candidate.application_id, {
        decision: deciding,
        reason: reason || undefined,
        comment: comment.trim() || undefined,
      })
      setDeciding(null)
      onDecided(updated)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível registrar a decisão. Tente de novo.')
    } finally {
      setSending(false)
    }
  }

  async function openResume() {
    if (!candidate.resume) return
    setOpening(true)
    try {
      const link = await getPresentationResume(token, candidate.application_id)
      const wide = typeof window.matchMedia === 'function' && window.matchMedia(WIDE_SCREEN).matches
      const inPage = link.inline && (candidate.resume.type !== 'pdf' || wide)
      if (inPage) setViewer({ url: link.url })
      else openResumeInNewTab(link)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível abrir o currículo.')
    } finally {
      setOpening(false)
    }
  }

  const facts: Array<[string, string | null]> = opinion
    ? [
        ['Pontos fortes', opinion.strengths],
        ['Pontos de atenção', opinion.concerns],
        ['Disponibilidade', opinion.availability],
        ['Pretensão salarial', opinion.salary_expectation],
        ['Comentário', opinion.comment],
      ]
    : []

  return (
    <article className="overflow-hidden rounded-2xl border border-[#e7e1d6] bg-white" aria-labelledby={`nome-${candidate.application_id}`}>
      <div className="grid gap-5 p-4 sm:p-6 md:grid-cols-[minmax(0,1fr)_15rem]">
        <div className="grid min-w-0 content-start gap-4">
          <header className="flex flex-wrap items-center gap-2">
            <h2 id={`nome-${candidate.application_id}`} className="font-display text-xl font-bold tracking-[-0.01em] text-ink-950">
              {candidate.name}
            </h2>
            <StatusBadge candidate={candidate} />
          </header>

          {candidate.summary ? (
            <section>
              <h3 className="text-xs font-semibold uppercase tracking-[0.12em] text-ink-400">Resumo profissional</h3>
              <p className="mt-1.5 whitespace-pre-line text-[0.95rem] leading-7 text-ink-900">{candidate.summary}</p>
            </section>
          ) : null}

          {opinion ? (
            <section className="rounded-xl bg-[#faf8f4] p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h3 className="text-sm font-bold text-ink-950">Parecer da AK Talent</h3>
                {opinion.recommendation_label ? (
                  <span className="rounded-full bg-white px-3 py-1 text-xs font-bold text-ink-800 ring-1 ring-[#e7e1d6]">{opinion.recommendation_label}</span>
                ) : null}
              </div>
              <dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2">
                {facts
                  .filter(([, value]) => value)
                  .map(([label, value]) => (
                    <div key={label} className={label === 'Pontos fortes' || label === 'Pontos de atenção' || label === 'Comentário' ? 'sm:col-span-2' : ''}>
                      <dt className="text-xs font-semibold uppercase tracking-[0.12em] text-ink-400">{label}</dt>
                      <dd className="mt-0.5 whitespace-pre-line leading-6 text-ink-900">{value}</dd>
                    </div>
                  ))}
              </dl>
            </section>
          ) : null}
        </div>

        <aside className="grid content-start gap-2.5 md:border-l md:border-[#efe9df] md:pl-5">
          {candidate.resume ? (
            <button
              type="button"
              onClick={() => void openResume()}
              disabled={opening}
              className={`inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold text-ink-950 transition hover:border-gold-500 disabled:opacity-70 ${focus}`}
            >
              {opening ? 'Abrindo…' : candidate.resume.type === 'docx' || candidate.resume.type === 'doc' ? 'Baixar currículo' : 'Ver currículo'}
            </button>
          ) : (
            <p className="text-xs leading-5 text-ink-600">Currículo disponível com a AK Talent, se precisar.</p>
          )}

          {candidate.status === 'pending' && !deciding ? (
            <>
              <button
                type="button"
                onClick={() => start('approve')}
                className={`inline-flex min-h-12 items-center justify-center rounded-lg bg-emerald-700 px-4 text-sm font-bold text-white transition hover:bg-emerald-800 ${focus}`}
              >
                Aprovar
              </button>
              <button
                type="button"
                onClick={() => start('reject')}
                className={`inline-flex min-h-12 items-center justify-center rounded-lg border border-red-300 bg-white px-4 text-sm font-bold text-red-800 transition hover:bg-red-50 ${focus}`}
              >
                Reprovar
              </button>
            </>
          ) : null}

          {candidate.status !== 'pending' ? (
            <div className={`rounded-lg p-3 text-sm leading-6 ${candidate.status === 'approved' ? 'bg-emerald-50 text-emerald-900' : 'bg-red-50 text-red-900'}`} role="status">
              <p className="font-semibold">
                {candidate.status === 'approved' ? 'Aprovado' : 'Recusado'}
                {candidate.decided_at ? ` em ${formatDateTime(candidate.decided_at)}` : ''}.
              </p>
              {candidate.decision_reason ? <p className="mt-1">{candidate.decision_reason.replace(/^Pelo link do cliente: (aprovou|recusou)\.\s*/, '')}</p> : null}
              <p className="mt-1 text-xs">
                {candidate.status === 'approved' ? 'A AK Talent vai combinar os próximos passos com você.' : 'Obrigado pelo retorno.'} Para mudar, fale com a AK Talent.
              </p>
            </div>
          ) : null}
        </aside>
      </div>

      {deciding ? (
        <form
          id={formId}
          onSubmit={(event) => {
            event.preventDefault()
            void send()
          }}
          className={`grid gap-3 border-t p-4 sm:p-6 ${deciding === 'approve' ? 'border-emerald-200 bg-emerald-50/60' : 'border-red-200 bg-red-50/60'}`}
        >
          <fieldset className="grid gap-2">
            <legend className="mb-1 text-sm font-bold text-ink-950">
              {deciding === 'approve' ? `Aprovar ${candidate.name}: por quê? (opcional)` : `Reprovar ${candidate.name}: qual o motivo?`}
            </legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {reasons.map((item) => (
                <label
                  key={item}
                  className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border bg-white px-3 text-sm ${reason === item ? 'border-ink-800 font-semibold' : 'border-slate-200'}`}
                >
                  <input
                    type="radio"
                    name={`motivo-${candidate.application_id}`}
                    value={item}
                    checked={reason === item}
                    onChange={() => {
                      setReason(item)
                      setError('')
                    }}
                    className="h-4 w-4"
                  />
                  {item}
                </label>
              ))}
            </div>
          </fieldset>
          <label className="grid gap-1.5 text-sm font-semibold text-ink-800">
            {reason === OTHER_REASON ? 'Escreva o motivo' : 'Comentário (opcional)'}
            <textarea
              value={comment}
              maxLength={500}
              onChange={(event) => {
                setComment(event.target.value)
                setError('')
              }}
              className="min-h-20 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-base font-normal text-ink-950 outline-none focus:border-gold-600"
            />
          </label>
          <p className="text-xs text-ink-600">A decisão é registrada e enviada à AK Talent. Para mudar depois, fale com a AK Talent.</p>
          {error ? (
            <p role="alert" className="text-sm font-semibold text-red-700">
              {error}
            </p>
          ) : null}
          <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
            <button type="button" onClick={() => setDeciding(null)} disabled={sending} className={`min-h-11 rounded-lg border border-slate-300 bg-white px-4 text-sm font-semibold ${focus}`}>
              Cancelar
            </button>
            <button
              type="submit"
              disabled={sending}
              className={`min-h-11 rounded-lg px-5 text-sm font-bold text-white disabled:opacity-70 ${deciding === 'approve' ? 'bg-emerald-700 hover:bg-emerald-800' : 'bg-red-700 hover:bg-red-800'} ${focus}`}
            >
              {sending ? 'Enviando…' : deciding === 'approve' ? 'Confirmar aprovação' : 'Confirmar recusa'}
            </button>
          </div>
        </form>
      ) : error ? (
        <p role="alert" className="px-4 pb-4 text-sm font-semibold text-red-700 sm:px-6">
          {error}
        </p>
      ) : null}

      {viewer && candidate.resume ? <ResumeViewer url={viewer.url} type={candidate.resume.type} name={candidate.name} onClose={() => setViewer(null)} /> : null}
    </article>
  )
}

export function PresentationPage() {
  const { token = '' } = useParams()
  const [data, setData] = useState<Presentation | null>(null)
  const [failure, setFailure] = useState<{ status: number; message: string } | null>(null)
  useNoIndex()

  useEffect(() => {
    let active = true
    getPresentation(token)
      .then((response) => {
        if (active) setData(response)
      })
      .catch((err: unknown) => {
        if (!active) return
        const status = err instanceof ApiError ? err.status : 0
        setFailure({ status, message: err instanceof Error ? err.message : 'Não foi possível abrir a apresentação.' })
      })
    return () => {
      active = false
    }
  }, [token])

  if (failure) {
    const title = failure.status === 410 ? 'Link indisponível' : failure.status === 404 ? 'Link não encontrado' : 'Não foi possível abrir'
    return (
      <Shell>
        <section className="mx-auto grid max-w-xl gap-3 rounded-2xl border border-[#e7e1d6] bg-white p-6 text-center sm:p-8">
          <h1 className="font-display text-2xl font-bold text-ink-950">{title}</h1>
          <p className="text-base leading-7 text-ink-700">{failure.message}</p>
        </section>
      </Shell>
    )
  }
  if (!data) {
    return (
      <Shell>
        <p className="text-sm text-ink-600">Carregando os candidatos…</p>
      </Shell>
    )
  }

  const pending = data.candidates.filter((candidate) => candidate.status === 'pending').length
  return (
    <Shell>
      <div className="grid gap-5">
        <section className="grid gap-2">
          <p className="text-sm font-semibold text-gold-800">{data.company_name}</p>
          <h1 className="font-display text-2xl font-bold tracking-[-0.02em] text-ink-950 sm:text-3xl">Finalistas para a vaga {data.job_title}</h1>
          <p className="max-w-3xl text-sm leading-6 text-ink-700">
            Candidatos entrevistados pela AK Talent. Veja o resumo, o parecer e o currículo de cada um e registre se aprova ou
            não. {pending ? `${pending === 1 ? '1 candidato aguarda' : `${pending} candidatos aguardam`} sua decisão.` : 'Todos já têm decisão.'}
          </p>
          <p className="text-xs text-ink-600">Link válido até {formatDateTime(data.expires_at)}.</p>
        </section>
        {data.candidates.length ? (
          data.candidates.map((candidate) => (
            <CandidateCard
              key={candidate.application_id}
              token={token}
              candidate={candidate}
              approveReasons={data.approve_reasons}
              rejectReasons={data.reject_reasons}
              onDecided={(updated) =>
                setData({
                  ...data,
                  candidates: data.candidates.map((item) => (item.application_id === updated.application_id ? updated : item)),
                })
              }
            />
          ))
        ) : (
          <p className="rounded-2xl border border-[#e7e1d6] bg-white p-6 text-sm text-ink-700">Nenhum candidato nesta apresentação no momento.</p>
        )}
      </div>
    </Shell>
  )
}
