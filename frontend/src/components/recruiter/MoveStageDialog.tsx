import type { FormEvent } from 'react'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { PANEL_BASE } from '../../panel/panelFormat'
import { RECOMMENDATION_BADGE, opinionReady } from '../../services/opinionFormat'
import { hireDefaults, otherActivePhrase } from '../../services/hireDefaults'
import { isClientResponse, moveOptionLabel } from '../../services/pipelineFormat'
import { getApplicationDetail, moveApplication } from '../../services/pipelineService'
import type { OpinionState, StageMoveResponse, StageOption, StageValue } from '../../types/pipeline'
import { BrandButton } from '../brand/BrandButton'
import { BrandNotice } from '../brand/BrandNotice'
import { brandHeading, brandInput, brandLabel } from '../brand/styles'

interface MoveStageDialogProps {
  applicationId: number
  candidateName: string
  currentLabel: string
  currentStage?: StageValue
  /** Client company: shown while AK waits for its answer to the report. */
  companyName?: string
  options: StageOption[]
  /** Other active candidates of the same job; offered to close as "Vaga preenchida" when hiring. */
  otherActiveCount: number
  /** Positions of the job (optional): one or none → the hire fills the job; more → keep it open. */
  openings?: number | null
  /** Destination already chosen (dragging a card onto a board column). */
  initialStage?: StageValue
  /** The AK opinion, when the caller has it (application page); otherwise it is fetched when "Enviado ao cliente" is chosen. */
  opinion?: OpinionState
  /** Opens the opinion form on the same screen; without it, the dialog links to the application page. */
  onWriteOpinion?: () => void
  onMoved: (response: StageMoveResponse) => void
  onClose: () => void
}

// "Mover para…" sheet: bottom sheet on phones, centered dialog on larger screens.
export function MoveStageDialog({
  applicationId,
  candidateName,
  currentLabel,
  currentStage,
  companyName,
  options,
  otherActiveCount,
  openings,
  initialStage,
  opinion,
  onWriteOpinion,
  onMoved,
  onClose,
}: MoveStageDialogProps) {
  const defaults = hireDefaults(openings)
  const [toStage, setToStage] = useState<StageValue | ''>(initialStage ?? '')
  const [note, setNote] = useState('')
  const [fetchedOpinion, setFetchedOpinion] = useState<OpinionState | null>(null)
  const [confirmNotRecommended, setConfirmNotRecommended] = useState(false)
  const [closeOthers, setCloseOthers] = useState(defaults.closeOthers)
  const [closeJob, setCloseJob] = useState(defaults.closeJob)
  const [confirming, setConfirming] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    panelRef.current?.querySelector<HTMLInputElement>('input[type="radio"]')?.focus()
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [onClose])

  const isFinalist = toStage === 'finalist'
  const opinionState = opinion ?? fetchedOpinion
  const current = opinionState?.opinion
  const readyForClient = opinionReady(opinionState)
  const notRecommended = readyForClient && current?.recommendation === 'not_recommend'

  // Job board: the cards do not carry the opinion, so look it up when "Enviado ao cliente" is chosen.
  useEffect(() => {
    if (!isFinalist || opinion || fetchedOpinion) return
    let active = true
    getApplicationDetail(applicationId)
      .then((response) => {
        if (active) setFetchedOpinion(response.opinion)
      })
      .catch(() => {
        if (active) setError('Não foi possível conferir o parecer. Tente de novo.')
      })
    return () => {
      active = false
    }
  }, [isFinalist, opinion, fetchedOpinion, applicationId])
  const isHiring = toStage === 'hired'
  const clientResponse = isClientResponse(currentStage, toStage)
  const canCloseOthers = isHiring && otherActiveCount > 0
  const willCloseOthers = canCloseOthers && closeOthers
  const willCloseJob = isHiring && closeJob

  async function submit() {
    if (!toStage) return
    setIsSaving(true)
    setError('')
    try {
      const response = await moveApplication(applicationId, {
        to_stage: toStage,
        note: note.trim() || undefined,
        confirm_not_recommended: isFinalist && notRecommended && confirmNotRecommended ? true : undefined,
        close_other_active: willCloseOthers ? true : undefined,
        close_job: willCloseJob ? true : undefined,
      })
      onMoved(response)
    } catch (err) {
      setConfirming(false)
      setError(err instanceof Error ? err.message : 'Não foi possível mover a candidatura.')
    } finally {
      setIsSaving(false)
    }
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    if (!toStage) {
      setError('Escolha para qual etapa mover.')
      return
    }
    if (isFinalist && !readyForClient) {
      setError('Preencha o parecer (pontos fortes e recomendação) antes de marcar como enviado ao cliente.')
      return
    }
    if (isFinalist && notRecommended && !confirmNotRecommended) {
      setError('O parecer diz “Não recomendo”. Marque a confirmação para enviar ao cliente mesmo assim.')
      return
    }
    if (clientResponse && !note.trim()) {
      setError('Escreva uma observação sobre a resposta do cliente.')
      return
    }
    if ((willCloseOthers || willCloseJob) && !confirming) {
      setConfirming(true)
      return
    }
    void submit()
  }

  return (
    <div className="fixed inset-0 z-50 flex items-end justify-center bg-ink-950/40 sm:items-center sm:p-4" onClick={onClose}>
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="move-stage-title"
        onClick={(event) => event.stopPropagation()}
        className="max-h-[92svh] w-full overflow-y-auto rounded-t-2xl bg-white p-5 shadow-2xl sm:max-w-lg sm:rounded-2xl sm:p-6"
      >
        <h2 id="move-stage-title" className={`text-xl ${brandHeading}`}>
          Mover {candidateName}
        </h2>
        <p className="mt-1 text-sm text-ink-600">Etapa atual: {currentLabel}</p>
        {currentStage === 'finalist' ? (
          <BrandNotice tone="info" className="mt-3">
            Aguardando a resposta do cliente{companyName ? <strong> {companyName}</strong> : null}. Quando ele responder,
            registre aqui.
          </BrandNotice>
        ) : null}

        {confirming ? (
          <div className="mt-5 grid gap-4">
            <BrandNotice tone="warning">
              Confirme: além de marcar {candidateName} como contratado,
              <ul className="mt-2 list-disc pl-5">
                {willCloseOthers ? (
                  <li>
                    {otherActivePhrase(otherActiveCount)} {otherActiveCount === 1 ? 'vai' : 'vão'} para <strong>Reprovado</strong> com
                    a observação “Vaga preenchida” (fica no histórico);
                  </li>
                ) : null}
                {willCloseJob ? (
                  <li>
                    a vaga será <strong>encerrada</strong> e sai do site (dá para publicar de novo pelo admin).
                  </li>
                ) : null}
              </ul>
            </BrandNotice>
            {error ? <BrandNotice tone="error">{error}</BrandNotice> : null}
            <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
              <BrandButton variant="secondary" onClick={() => setConfirming(false)} disabled={isSaving}>
                Voltar
              </BrandButton>
              <BrandButton variant="primary" isLoading={isSaving} onClick={() => void submit()}>
                Sim, confirmar
              </BrandButton>
            </div>
          </div>
        ) : (
          <form onSubmit={handleSubmit} className="mt-5 grid gap-4">
            <fieldset className="grid gap-2">
              <legend className="mb-1 text-sm font-semibold text-ink-800">Mover para</legend>
              {options.map((option) => (
                <label
                  key={option.value}
                  className={`flex min-h-12 cursor-pointer items-center gap-3 rounded-lg border px-4 py-3 text-base transition ${
                    toStage === option.value ? 'border-gold-600 bg-gold-50' : 'border-slate-200 hover:border-slate-300'
                  }`}
                >
                  <input
                    type="radio"
                    name="to_stage"
                    value={option.value}
                    checked={toStage === option.value}
                    onChange={() => setToStage(option.value)}
                    className="h-4 w-4"
                  />
                  {moveOptionLabel(currentStage, option)}
                </label>
              ))}
            </fieldset>

            {isFinalist ? (
              !opinionState ? (
                <p className="text-sm text-ink-600">Conferindo o parecer…</p>
              ) : readyForClient && current ? (
                <div className="grid gap-2 rounded-lg border border-slate-200 p-4 text-sm">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-semibold text-ink-800">Parecer que vai ao cliente</span>
                    {current.recommendation ? (
                      <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${RECOMMENDATION_BADGE[current.recommendation]}`}>{current.recommendation_label}</span>
                    ) : null}
                  </div>
                  <p className="line-clamp-3 whitespace-pre-line text-ink-700">{current.strengths}</p>
                  {notRecommended ? (
                    <label className="mt-1 flex gap-3 rounded-lg bg-red-50 p-3 leading-6 text-red-900">
                      <input
                        type="checkbox"
                        checked={confirmNotRecommended}
                        onChange={(event) => {
                          setConfirmNotRecommended(event.target.checked)
                          setError('')
                        }}
                        className="mt-1 h-4 w-4"
                      />
                      <span>O parecer diz <strong>Não recomendo</strong>. Enviar ao cliente mesmo assim.</span>
                    </label>
                  ) : null}
                </div>
              ) : (
                <BrandNotice tone="warning">
                  <p>
                    {current?.imported
                      ? 'O parecer desta candidatura é antigo, em texto livre. Complete a recomendação e os pontos fortes antes de enviar ao cliente.'
                      : 'Falta o parecer da entrevista. Ele é obrigatório para enviar ao cliente.'}
                  </p>
                  {onWriteOpinion ? (
                    <button type="button" onClick={onWriteOpinion} className="mt-2 font-semibold text-ink-950 underline underline-offset-2">
                      {current ? 'Completar o parecer' : 'Escrever o parecer'}
                    </button>
                  ) : (
                    <Link to={`${PANEL_BASE}/candidaturas/${applicationId}?parecer=1`} className="mt-2 inline-block font-semibold text-ink-950 underline underline-offset-2">
                      Abrir a candidatura para escrever o parecer
                    </Link>
                  )}
                </BrandNotice>
              )
            ) : null}

            {canCloseOthers ? (
              <label className="flex gap-3 rounded-lg border border-slate-200 p-4 text-sm leading-6 text-ink-700">
                <input type="checkbox" checked={closeOthers} onChange={(event) => setCloseOthers(event.target.checked)} className="mt-1 h-4 w-4" />
                <span>
                  <strong>Vaga preenchida:</strong> mover também {otherActivePhrase(otherActiveCount)} desta vaga para “Reprovado”.
                </span>
              </label>
            ) : null}

            {isHiring ? (
              <fieldset className="grid gap-2 rounded-lg border border-slate-200 p-4">
                <legend className="px-1 text-sm font-semibold text-ink-800">E a vaga?</legend>
                <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-ink-700">
                  <input type="radio" name="job_after_hire" checked={closeJob} onChange={() => setCloseJob(true)} className="h-4 w-4" />
                  Encerrar a vaga (sai do site)
                </label>
                <label className="flex min-h-11 cursor-pointer items-center gap-3 text-sm text-ink-700">
                  <input type="radio" name="job_after_hire" checked={!closeJob} onChange={() => setCloseJob(false)} className="h-4 w-4" />
                  Manter aberta (há mais posições)
                </label>
                {openings && openings > 1 ? (
                  <p className="text-xs text-ink-600">Esta vaga tem {openings} posições.</p>
                ) : null}
              </fieldset>
            ) : null}

            <label className={brandLabel}>
              {clientResponse ? 'O que o cliente respondeu (obrigatório)' : 'Observação (opcional, só a equipe AK vê)'}
              {clientResponse ? (
                <span className="text-xs font-normal text-ink-600">Fica no histórico da candidatura. Ex.: retorno pelo WhatsApp e o motivo.</span>
              ) : null}
              <textarea className={`${brandInput} min-h-20 py-3`} value={note} maxLength={2000} onChange={(event) => setNote(event.target.value)} />
            </label>

            {error ? <BrandNotice tone="error">{error}</BrandNotice> : null}

            <div className="flex flex-col-reverse gap-3 sm:flex-row sm:justify-end">
              <BrandButton variant="secondary" onClick={onClose}>
                Cancelar
              </BrandButton>
              <BrandButton type="submit" variant="navy" isLoading={isSaving} disabled={isFinalist && !readyForClient}>
                Mover
              </BrandButton>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
