import { useState } from 'react'
import { SaveButton } from '../components/ui'
import { useSaveState } from '../hooks/useSaveState'
import { generateAIResume } from '../services/aiResumeService'
import { pagesWarning } from '../services/aiResumeFormat'
import { formatDateTime } from '../services/pipelineFormat'
import type { AIResumeState } from '../types/pipeline'
import type { ResumeFile } from '../types/user'
import { AIResumeReview } from './AIResumeReview'
import { panelButton } from './panelStyles'

interface AIResumeSectionProps {
  applicationId: number
  candidateName: string
  originalFile: ResumeFile | null | undefined
  state: AIResumeState
  onChange: (state: AIResumeState) => void
  onApproved: () => void
}

const IMAGE_NOTICE =
  'A imagem completa do currículo, inclusive telefone, e-mail ou endereço que estiverem nela, será enviada à OpenAI só para ler as informações profissionais. O envio fica registrado.'

// "Versão AK Talent" inside "Currículo para o cliente": the AI reorganizes the résumé without contacts; the team reviews
// it next to the original and approves it (it then becomes the résumé on the client link).
export function AIResumeSection({ applicationId, candidateName, originalFile, state, onChange, onApproved }: AIResumeSectionProps) {
  const [reviewing, setReviewing] = useState(false)
  const [confirmImage, setConfirmImage] = useState(false)
  // A PDF without text: offer reading the image.
  const [scanned, setScanned] = useState(false)
  const generate = useSaveState()
  const current = state.current
  const offerImage = state.resume_kind === 'image' || scanned

  async function run(source: 'text' | 'image') {
    setConfirmImage(false)
    const ok = await generate.run(async () => {
      try {
        onChange(await generateAIResume(applicationId, source, source === 'image'))
      } catch (err) {
        if (err instanceof Error && /escaneado/.test(err.message)) setScanned(true)
        throw err
      }
    }, 'Não foi possível gerar a versão agora. Tente de novo em instantes.')
    if (ok) setReviewing(true)
  }

  const warning = pagesWarning(current?.page_count, state.max_pages)

  return (
    <div className="grid gap-2 rounded-xl border border-[#e7e1d6] bg-[#faf8f4] p-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-bold text-ink-950">Versão AK Talent (sem contatos, por IA)</h3>
        {current ? (
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-bold ${current.status === 'approved' ? 'bg-emerald-100 text-emerald-900' : 'bg-gold-100 text-gold-800'}`}>
            {current.status === 'approved' ? 'Aprovada' : 'Rascunho'}
          </span>
        ) : null}
      </div>
      <p className="text-xs leading-5 text-ink-700">
        A IA reorganiza só o que está no currículo, no modelo da AK Talent, sem telefone, e-mail, endereço, documentos ou dados
        pessoais. Você confere com o original e aprova; aprovada, ela vira o currículo do link do cliente.
      </p>

      {current ? (
        <p className="text-xs text-ink-600">
          Versão {current.version} · {current.created_by_name ?? 'Equipe AK'} em {formatDateTime(current.created_at)}
          {current.page_count ? ` · ${current.page_count} ${current.page_count === 1 ? 'página' : 'páginas'}` : ''}
          {current.image_sent ? ' · imagem enviada à OpenAI' : ''}
        </p>
      ) : null}
      {current?.contacts_found.length ? (
        <p className="text-sm font-semibold text-red-800">Possíveis contatos no texto: {current.contacts_found.join(', ')}. Revise antes de aprovar.</p>
      ) : null}
      {warning ? <p className="text-xs text-gold-800">{warning}</p> : null}

      <div className="flex flex-wrap items-start gap-2">
        {current ? (
          <button type="button" className={panelButton.navy} onClick={() => setReviewing(true)}>
            {current.status === 'approved' ? 'Ver e editar' : 'Revisar e aprovar'}
          </button>
        ) : null}
        {state.resume_kind === 'text' ? (
          <SaveButton
            type="button"
            variant="secondary"
            state={generate.state}
            label={current ? 'Gerar de novo' : 'Gerar currículo sem contatos'}
            savingLabel="Gerando… (até 1 minuto)"
            savedLabel="Rascunho pronto ✓"
            error={offerImage ? '' : generate.error}
            disabled={Boolean(state.blocker)}
            onClick={() => void run('text')}
          />
        ) : null}
        {offerImage && !confirmImage ? (
          <button type="button" className={panelButton.outline} disabled={Boolean(state.blocker) || generate.state === 'saving'} onClick={() => setConfirmImage(true)}>
            {generate.state === 'saving' ? 'Lendo a imagem… (até 1 minuto)' : 'Ler a imagem com IA'}
          </button>
        ) : null}
      </div>
      {offerImage && generate.error ? <p role="alert" className="text-sm font-semibold text-red-700">{generate.error}</p> : null}
      {confirmImage ? (
        <div className="grid gap-2 rounded-lg border border-gold-100 bg-gold-50 p-3 text-sm text-gold-800" role="alertdialog" aria-label="Confirmar envio da imagem">
          <p>{IMAGE_NOTICE}</p>
          <div className="flex flex-wrap gap-2">
            <button type="button" className={panelButton.navy} onClick={() => void run('image')}>
              Enviar a imagem e gerar
            </button>
            <button type="button" className={panelButton.outline} onClick={() => setConfirmImage(false)}>
              Cancelar
            </button>
          </div>
        </div>
      ) : null}
      {state.blocker ? <p className="text-xs text-ink-600">{state.blocker}</p> : null}

      {reviewing && current ? (
        <AIResumeReview
          key={`${current.version}-${current.status}`}
          applicationId={applicationId}
          candidateName={candidateName}
          originalFile={originalFile}
          state={state}
          onChange={onChange}
          onApproved={onApproved}
          onClose={() => setReviewing(false)}
        />
      ) : null}
    </div>
  )
}
