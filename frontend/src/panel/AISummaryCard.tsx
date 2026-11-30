import { useState } from 'react'
import { brandInput } from '../components/brand/styles'
import { SaveButton } from '../components/ui'
import { useSaveState } from '../hooks/useSaveState'
import { formatDateTime } from '../services/pipelineFormat'
import { approveAISummary, editAISummary, generateAISummary } from '../services/pipelineService'
import type { AISummary, AISummaryState } from '../types/pipeline'
import { panelButton } from './panelStyles'

interface AISummaryCardProps {
  applicationId: number
  state: AISummaryState
  onChange: (state: AISummaryState) => void
}

const MAX_BODY = 4000

function metaLine(summary: AISummary): string {
  const parts = [`Versão ${summary.version}`]
  if (summary.origin === 'ai') parts.push(`gerado por ${summary.created_by_name ?? 'Equipe AK'} em ${formatDateTime(summary.created_at)}`)
  else parts.push(`escrito por ${summary.created_by_name ?? 'Equipe AK'} em ${formatDateTime(summary.created_at)}`)
  if (summary.edited_at) parts.push(`editado por ${summary.edited_by_name ?? 'Equipe AK'} em ${formatDateTime(summary.edited_at)}`)
  return parts.join(' · ')
}

function usageLine(summary: AISummary): string | null {
  if (!summary.model) return null
  const tokens = (summary.input_tokens ?? 0) + (summary.output_tokens ?? 0)
  return tokens ? `${summary.model} · ${tokens.toLocaleString('pt-BR')} tokens` : summary.model
}

// Summary for the client, drafted by AI from the résumé (without contact data) and the opinion. A person edits and
// approves it; only an approved version goes to the client, and who approved it is recorded.
export function AISummaryCard({ applicationId, state, onChange }: AISummaryCardProps) {
  const current = state.current
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState('')
  const [confirmRegenerate, setConfirmRegenerate] = useState(false)
  // Off: the AI gets only the opinion, the profile and the job (the résumé is not sent).
  const [useResume, setUseResume] = useState(true)
  const generate = useSaveState()
  const save = useSaveState()
  const approve = useSaveState()

  const isDraft = current?.status === 'draft'
  const olderApproved = isDraft && state.approved ? state.approved : null
  const editedDraft = Boolean(isDraft && current?.edited_at)

  async function runGenerate() {
    setConfirmRegenerate(false)
    await generate.run(async () => onChange(await generateAISummary(applicationId, useResume)), 'Não foi possível gerar o resumo agora. Tente de novo em instantes.')
  }

  function askGenerate() {
    if (editedDraft) setConfirmRegenerate(true)
    else void runGenerate()
  }

  async function saveText() {
    if (!current) return
    if (!text.trim()) {
      save.fail('Escreva o resumo antes de salvar.')
      return
    }
    const ok = await save.run(async () => onChange(await editAISummary(applicationId, text, current.version)), 'Não foi possível salvar o resumo.')
    if (ok) window.setTimeout(() => setEditing(false), 900)
  }

  const generateButton = (
    <SaveButton
      type="button"
      variant={current ? 'secondary' : 'primary'}
      state={generate.state}
      label={current ? 'Gerar de novo com IA' : 'Gerar resumo com IA'}
      savingLabel="Gerando… (até 1 minuto)"
      savedLabel="Rascunho pronto ✓"
      error={generate.error}
      disabled={!state.can_generate}
      onClick={askGenerate}
    />
  )

  return (
    <section id="resumo-ia" className="grid scroll-mt-20 gap-3 rounded-2xl border border-[#e7e1d6] bg-white p-4">
      <header className="flex items-center justify-between gap-2">
        <h2 className="font-display text-base font-bold text-ink-950">Resumo para o cliente</h2>
        {current && !editing ? (
          <span
            className={`rounded-full px-2.5 py-1 text-xs font-bold ${current.status === 'approved' ? 'bg-emerald-100 text-emerald-900' : 'bg-gold-100 text-gold-800'}`}
          >
            {current.status === 'approved' ? 'Aprovado' : 'Rascunho'}
          </span>
        ) : null}
      </header>

      {!current ? (
        <p className="text-sm text-ink-700">
          A IA escreve um rascunho a partir do parecer, do perfil e do currículo, sem telefone, e-mail, endereço ou
          documentos. Você revisa e aprova antes de qualquer envio.
        </p>
      ) : editing ? (
        <div className="grid gap-2">
          <label htmlFor="ai-summary-text" className="sr-only">
            Texto do resumo
          </label>
          <textarea
            id="ai-summary-text"
            className={`${brandInput} min-h-56 py-2.5 text-sm leading-6`}
            value={text}
            maxLength={MAX_BODY}
            onChange={(event) => {
              setText(event.target.value)
              if (save.error) save.clearError()
            }}
          />
          <SaveButton
            type="button"
            state={save.state}
            label={current.status === 'approved' ? 'Salvar como novo rascunho' : 'Salvar texto'}
            error={save.error}
            onClick={() => void saveText()}
            aside={
              <button type="button" className={`${panelButton.outline} min-h-11`} onClick={() => setEditing(false)} disabled={save.state === 'saving'}>
                Cancelar
              </button>
            }
          />
          {current.status === 'approved' ? (
            <p className="text-xs text-ink-600">O cliente continua vendo a versão aprovada até você aprovar a nova.</p>
          ) : null}
        </div>
      ) : (
        <>
          <p className="whitespace-pre-line rounded-lg bg-[#faf8f4] px-3 py-2.5 text-sm leading-6 text-ink-900">{current.body}</p>
          <p className="text-xs text-ink-600">
            {metaLine(current)}
            {usageLine(current) ? <span className="block">{usageLine(current)}</span> : null}
          </p>
          {current.status === 'approved' ? (
            <p className="text-sm font-semibold text-emerald-800">
              ✓ Aprovado por {current.approved_by_name ?? 'Equipe AK'} em {current.approved_at ? formatDateTime(current.approved_at) : ''}
            </p>
          ) : null}
        </>
      )}

      {current?.resume_note && !editing ? (
        <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs leading-5 text-ink-700">{current.resume_note}</p>
      ) : null}
      {olderApproved && !editing ? (
        <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs leading-5 text-ink-700">
          O cliente vê a versão {olderApproved.version}, aprovada em {olderApproved.approved_at ? formatDateTime(olderApproved.approved_at) : ''}, até você aprovar este rascunho.
        </p>
      ) : null}
      {state.opinion_changed && !editing ? (
        <p className="rounded-lg border border-gold-100 bg-gold-50 px-3 py-2 text-sm text-gold-800">
          O parecer mudou depois da aprovação deste resumo. Confira se o texto ainda está de acordo.
        </p>
      ) : null}

      {!editing ? (
        <div className="grid gap-2">
          {isDraft && current ? (
            <SaveButton
              type="button"
              state={approve.state}
              label="Aprovar para envio"
              savingLabel="Aprovando…"
              savedLabel="Aprovado ✓"
              error={approve.error}
              onClick={() => void approve.run(async () => onChange(await approveAISummary(applicationId, current.version)), 'Não foi possível aprovar o resumo.')}
            />
          ) : null}
          <div className="flex flex-wrap items-start gap-2">
            {current ? (
              <button
                type="button"
                className={`${panelButton.outline} min-h-11`}
                onClick={() => {
                  setText(current.body)
                  save.clearError()
                  setEditing(true)
                }}
              >
                Editar texto
              </button>
            ) : null}
            {confirmRegenerate ? null : generateButton}
          </div>
          {state.can_generate ? (
            <label className="flex items-center gap-2 text-sm text-ink-800">
              <input type="checkbox" checked={useResume} onChange={(event) => setUseResume(event.target.checked)} className="h-4 w-4" />
              Usar o currículo no resumo
              {!useResume ? <span className="text-xs text-ink-600">(só o parecer, o perfil e a vaga)</span> : null}
            </label>
          ) : null}
          {confirmRegenerate ? (
            <div className="grid gap-2 rounded-lg border border-gold-100 bg-gold-50 p-3 text-sm text-gold-800">
              <p>Este rascunho foi editado. Um rascunho novo fica no lugar dele (o texto editado não vai para o cliente).</p>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={panelButton.navy} onClick={() => void runGenerate()}>
                  Gerar mesmo assim
                </button>
                <button type="button" className={panelButton.outline} onClick={() => setConfirmRegenerate(false)}>
                  Manter o rascunho
                </button>
              </div>
            </div>
          ) : null}
          {!state.can_generate && state.blocker ? <p className="text-xs text-ink-600">{state.blocker}</p> : null}
        </div>
      ) : null}
    </section>
  )
}
