import { useRef, useState } from 'react'
import { useSaveState } from '../hooks/useSaveState'
import { hideResumeFromClient, showOriginalToClient, uploadRedactedResume } from '../services/clientLinkService'
import { formatDateTime } from '../services/pipelineFormat'
import { RESUME_ACCEPT } from '../services/resumeFile'
import type { ClientResumeState } from '../types/pipeline'
import { panelButton } from './panelStyles'

interface ClientResumeCardProps {
  applicationId: number
  state: ClientResumeState
  onChange: (state: ClientResumeState) => void
}

// What the client sees of the résumé on the presentation link. Nothing until the team chooses: the candidate's own
// file after checking it has no phone, e-mail or address, or a version without contacts attached here.
export function ClientResumeCard({ applicationId, state, onChange }: ClientResumeCardProps) {
  const [checked, setChecked] = useState(false)
  const action = useSaveState()
  const fileInput = useRef<HTMLInputElement>(null)
  const current = state.current

  const run = (task: () => Promise<ClientResumeState>, fallback: string) =>
    action.run(async () => {
      onChange(await task())
      setChecked(false)
    }, fallback)

  let status: { text: string; tone: string }
  if (!current) status = { text: 'O cliente não vê o currículo.', tone: 'bg-slate-50 text-ink-700 border-slate-200' }
  else if (!current.valid)
    status = { text: 'O candidato trocou o arquivo depois da conferência. O cliente não vê nada até você conferir de novo.', tone: 'bg-gold-50 text-gold-800 border-gold-100' }
  else if (current.mode === 'original')
    status = {
      text: `O cliente vê o currículo enviado (${current.name ?? 'arquivo'}), conferido por ${current.set_by_name ?? 'Equipe AK'} em ${current.set_at ? formatDateTime(current.set_at) : ''}.`,
      tone: 'bg-emerald-50 text-emerald-900 border-emerald-200',
    }
  else
    status = {
      text: `O cliente vê a versão sem contatos (${current.name ?? 'arquivo'}), anexada por ${current.set_by_name ?? 'Equipe AK'} em ${current.set_at ? formatDateTime(current.set_at) : ''}.`,
      tone: 'bg-emerald-50 text-emerald-900 border-emerald-200',
    }

  return (
    <section id="curriculo-cliente" className="grid scroll-mt-20 gap-3 rounded-2xl border border-[#e7e1d6] bg-white p-4">
      <h2 className="font-display text-base font-bold text-ink-950">Currículo para o cliente</h2>
      <p className={`rounded-lg border px-3 py-2 text-sm leading-6 ${status.tone}`} role="status">
        {action.state === 'saving' ? 'Salvando…' : status.text}
      </p>

      {state.original_available ? (
        <div className="grid gap-2">
          <label className="flex gap-3 text-sm leading-6 text-ink-800">
            <input type="checkbox" checked={checked} onChange={(event) => setChecked(event.target.checked)} className="mt-1 h-4 w-4" />
            <span>Conferi o arquivo enviado: não tem telefone, e-mail nem endereço.</span>
          </label>
          <button
            type="button"
            className={`${panelButton.outline} sm:w-fit`}
            disabled={!checked || action.state === 'saving'}
            onClick={() => void run(() => showOriginalToClient(applicationId), 'Não foi possível salvar.')}
          >
            Mostrar este currículo ao cliente
          </button>
        </div>
      ) : (
        <p className="text-xs text-ink-600">O candidato não tem arquivo de currículo. Anexe uma versão para o cliente, se quiser.</p>
      )}

      <div className="flex flex-wrap gap-2">
        <button type="button" className={panelButton.outline} disabled={action.state === 'saving'} onClick={() => fileInput.current?.click()}>
          Anexar versão sem contatos
        </button>
        {current ? (
          <button type="button" className={panelButton.link} disabled={action.state === 'saving'} onClick={() => void run(() => hideResumeFromClient(applicationId), 'Não foi possível salvar.')}>
            Não mostrar currículo
          </button>
        ) : null}
      </div>
      <input
        ref={fileInput}
        type="file"
        accept={RESUME_ACCEPT}
        className="sr-only"
        tabIndex={-1}
        aria-label="Arquivo da versão sem contatos"
        onChange={(event) => {
          const file = event.target.files?.[0]
          event.target.value = ''
          if (file) void run(() => uploadRedactedResume(applicationId, file), 'Não foi possível anexar o arquivo.')
        }}
      />
      {action.state === 'saved' ? <p className="text-sm font-semibold text-emerald-700">Salvo ✓</p> : null}
      {action.error ? (
        <p role="alert" className="text-sm font-semibold text-red-700">
          {action.error}
        </p>
      ) : null}
    </section>
  )
}
