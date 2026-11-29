import type { FormEvent } from 'react'
import { useEffect, useRef, useState } from 'react'
import { brandInput, brandLabel } from '../components/brand/styles'
import { SaveButton } from '../components/ui'
import { useSaveState } from '../hooks/useSaveState'
import {
  AVAILABILITY_SUGGESTIONS,
  OPINION_LIMITS,
  RECOMMENDATION_BADGE,
  RECOMMENDATION_OPTIONS,
  concernsRequired,
  draftFrom,
  draftPayload,
  draftProblem,
  type OpinionDraft,
} from '../services/opinionFormat'
import { formatDateTime } from '../services/pipelineFormat'
import { saveOpinion } from '../services/pipelineService'
import type { Opinion, OpinionState } from '../types/pipeline'
import { panelButton, panelFocus } from './panelStyles'

interface OpinionCardProps {
  applicationId: number
  state: OpinionState
  /** From the candidate's profile; suggested the first time. */
  profileSalary?: number | null
  editing: boolean
  onEditingChange: (editing: boolean) => void
  onSaved: (state: OpinionState) => void
}

const factLabel = 'text-xs font-semibold uppercase tracking-[0.12em] text-ink-400'

function OpinionFacts({ opinion }: { opinion: Opinion }) {
  const rows: Array<[string, string | null]> = [
    ['Pontos fortes', opinion.strengths],
    ['Pontos de atenção', opinion.concerns],
    ['Disponibilidade', opinion.availability],
    ['Pretensão salarial', opinion.salary_expectation],
    ['Comentário', opinion.comment],
  ]
  return (
    <dl className="grid gap-2 text-sm">
      {rows
        .filter(([, value]) => value)
        .map(([label, value]) => (
          <div key={label}>
            <dt className={factLabel}>{label}</dt>
            <dd className="mt-0.5 whitespace-pre-line text-ink-900">{value}</dd>
          </div>
        ))}
    </dl>
  )
}

function RecommendationBadge({ opinion }: { opinion: Opinion }) {
  if (!opinion.recommendation) return <span className="rounded-full bg-slate-100 px-2.5 py-1 text-xs font-semibold text-ink-700">Sem recomendação</span>
  return <span className={`rounded-full px-2.5 py-1 text-xs font-bold ${RECOMMENDATION_BADGE[opinion.recommendation]}`}>{opinion.recommendation_label}</span>
}

const byline = (opinion: Opinion) => `Versão ${opinion.version} · ${opinion.author_name ?? 'Equipe AK'} · ${formatDateTime(opinion.created_at)}`

// AK opinion after the interview: what goes to the client with the candidate. Required for "Enviado ao cliente";
// every edit is a new version and the earlier ones stay below.
export function OpinionCard({ applicationId, state, profileSalary, editing, onEditingChange, onSaved }: OpinionCardProps) {
  const current = state.opinion
  const [draft, setDraft] = useState<OpinionDraft>(() => draftFrom(current, profileSalary))
  const [invalidField, setInvalidField] = useState('')
  const save = useSaveState()
  const sectionRef = useRef<HTMLElement>(null)

  // Opening the form (here or from "Mover para…") starts from the current version and brings it into view.
  useEffect(() => {
    if (!editing) return
    sectionRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })
    sectionRef.current?.querySelector<HTMLInputElement>('input[name="opinion_recommendation"]')?.focus({ preventScroll: true })
  }, [editing])

  function open() {
    setDraft(draftFrom(current, profileSalary))
    setInvalidField('')
    save.clearError()
    onEditingChange(true)
  }

  const set = (field: keyof OpinionDraft) => (value: string) => {
    setDraft((previous) => ({ ...previous, [field]: value }))
    // The message under the button goes away as soon as the field is being fixed.
    if (invalidField) setInvalidField('')
    if (save.error) save.clearError()
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const problem = draftProblem(draft)
    if (problem) {
      setInvalidField(problem.field)
      save.fail(problem.message)
      document.getElementById(problem.field)?.focus()
      return
    }
    const ok = await save.run(async () => onSaved(await saveOpinion(applicationId, draftPayload(draft, current?.version ?? null))), 'Não foi possível salvar o parecer.')
    if (ok) window.setTimeout(() => onEditingChange(false), 900)
  }

  const invalid = (field: string) => (invalidField === field ? 'border-red-500 ring-1 ring-red-500' : '')
  const needsConcerns = concernsRequired(draft.recommendation)

  return (
    <section ref={sectionRef} id="parecer" className="grid scroll-mt-20 gap-3 rounded-2xl border border-[#e7e1d6] bg-white p-4">
      <header className="flex items-center justify-between gap-2">
        <h2 className="font-display text-base font-bold text-ink-950">Parecer</h2>
        {current && !editing && state.can_edit ? (
          <button type="button" className={panelButton.link} onClick={open}>
            Editar
          </button>
        ) : null}
      </header>

      {editing ? (
        <form onSubmit={(event) => void handleSubmit(event)} className="grid gap-3" noValidate>
          <p className="text-xs text-ink-600">Vai para o cliente junto com o candidato. Seja objetivo.</p>
          <fieldset className="grid gap-1.5">
            <legend className="mb-1 text-sm font-semibold text-ink-800">Recomendação</legend>
            <div id="opinion_recommendation" tabIndex={-1} className={`grid gap-1.5 rounded-lg ${invalid('opinion_recommendation')}`}>
              {RECOMMENDATION_OPTIONS.map((option) => (
                <label
                  key={option.value}
                  className={`flex min-h-11 cursor-pointer items-center gap-3 rounded-lg border px-3 text-sm font-semibold transition ${
                    draft.recommendation === option.value ? option.tone : 'border-slate-200 text-ink-800 hover:border-slate-300'
                  }`}
                >
                  <input
                    type="radio"
                    name="opinion_recommendation"
                    value={option.value}
                    checked={draft.recommendation === option.value}
                    onChange={() => set('recommendation')(option.value)}
                    className="h-4 w-4"
                  />
                  {option.label}
                </label>
              ))}
            </div>
          </fieldset>

          <label className={brandLabel}>
            Pontos fortes
            <textarea
              id="opinion_strengths"
              className={`${brandInput} min-h-20 py-2.5 ${invalid('opinion_strengths')}`}
              value={draft.strengths}
              maxLength={OPINION_LIMITS.text}
              placeholder="Ex.: Comunicação clara, 3 anos em atendimento, boa postura na entrevista."
              onChange={(event) => set('strengths')(event.target.value)}
            />
          </label>
          <label className={brandLabel}>
            <span>
              Pontos de atenção{' '}
              <span className="font-normal text-ink-600">{needsConcerns ? '(obrigatório com esta recomendação)' : '(opcional)'}</span>
            </span>
            <textarea
              id="opinion_concerns"
              className={`${brandInput} min-h-16 py-2.5 ${invalid('opinion_concerns')}`}
              value={draft.concerns}
              maxLength={OPINION_LIMITS.text}
              onChange={(event) => set('concerns')(event.target.value)}
            />
          </label>
          <div className="grid gap-3 @container">
            <div className="grid gap-3 @[18rem]:grid-cols-2">
              <label className={brandLabel}>
                Disponibilidade
                <input
                  className={`${brandInput} h-11`}
                  value={draft.availability}
                  maxLength={OPINION_LIMITS.short}
                  list="opinion-availability"
                  placeholder="Ex.: Imediata"
                  onChange={(event) => set('availability')(event.target.value)}
                />
              </label>
              <label className={brandLabel}>
                Pretensão salarial
                <input
                  className={`${brandInput} h-11`}
                  value={draft.salaryExpectation}
                  maxLength={OPINION_LIMITS.short}
                  placeholder="Ex.: R$ 2.500 + VT"
                  onChange={(event) => set('salaryExpectation')(event.target.value)}
                />
              </label>
            </div>
            <div className="flex flex-wrap gap-1.5" aria-label="Sugestões de disponibilidade">
              {AVAILABILITY_SUGGESTIONS.map((item) => (
                <button
                  key={item}
                  type="button"
                  onClick={() => set('availability')(item)}
                  className={`min-h-8 rounded-full border px-3 text-xs font-semibold transition ${panelFocus} ${
                    draft.availability === item ? 'border-ink-950 bg-ink-950 text-white' : 'border-slate-300 bg-white text-ink-700 hover:border-gold-500'
                  }`}
                >
                  {item}
                </button>
              ))}
            </div>
            <datalist id="opinion-availability">
              {AVAILABILITY_SUGGESTIONS.map((item) => (
                <option key={item} value={item} />
              ))}
            </datalist>
          </div>
          <label className={brandLabel}>
            <span>
              Comentário <span className="font-normal text-ink-600">(opcional)</span>
            </span>
            <textarea
              className={`${brandInput} min-h-16 py-2.5`}
              value={draft.comment}
              maxLength={OPINION_LIMITS.text}
              onChange={(event) => set('comment')(event.target.value)}
            />
          </label>

          <SaveButton
            type="submit"
            state={save.state}
            label={current ? 'Salvar nova versão' : 'Salvar parecer'}
            error={save.error}
            aside={
              <button type="button" className={`${panelButton.outline} min-h-11`} onClick={() => onEditingChange(false)} disabled={save.state === 'saving'}>
                Cancelar
              </button>
            }
          />
        </form>
      ) : current ? (
        <>
          <div className="flex flex-wrap items-center gap-2">
            <RecommendationBadge opinion={current} />
            <span className="text-xs text-ink-600">{byline(current)}</span>
          </div>
          {current.imported ? (
            <p className="rounded-lg border border-gold-100 bg-gold-50 px-3 py-2 text-sm text-gold-800">
              Parecer antigo, em texto livre. Complete a recomendação e os pontos fortes antes de enviar ao cliente de novo.
            </p>
          ) : null}
          <OpinionFacts opinion={current} />
        </>
      ) : state.can_edit ? (
        <div className="grid gap-2">
          <p className="text-sm text-ink-700">Ainda sem parecer. Preencha depois da entrevista: é obrigatório para enviar ao cliente.</p>
          <button type="button" className={`${panelButton.navy} sm:w-fit`} onClick={open}>
            Escrever parecer
          </button>
        </div>
      ) : (
        <p className="text-sm text-ink-600">O parecer é escrito a partir da etapa “Entrevista AK”.</p>
      )}

      {state.history.length && !editing ? (
        <details className="group rounded-lg bg-[#faf8f4] px-3 py-2">
          <summary className={`cursor-pointer text-sm font-semibold text-ink-800 ${panelFocus}`}>
            Versões anteriores ({state.history.length})
          </summary>
          <ol className="mt-2 grid gap-3">
            {state.history.map((opinion) => (
              <li key={opinion.version} className="grid gap-1.5 border-l-2 border-[#e7e1d6] pl-3">
                <div className="flex flex-wrap items-center gap-2">
                  <RecommendationBadge opinion={opinion} />
                  <span className="text-xs text-ink-600">{byline(opinion)}</span>
                </div>
                <OpinionFacts opinion={opinion} />
              </li>
            ))}
          </ol>
        </details>
      ) : null}
    </section>
  )
}
