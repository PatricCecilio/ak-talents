import type { ChangeEvent } from 'react'
import { useEffect, useRef, useState } from 'react'
import { SAVED_MS } from '../../hooks/useSaveState'
import { RESUME_ACCEPT, RESUME_FORMATS_TEXT, formatFileSize, resumeFileError, resumeTypeLabel } from '../../services/resumeFile'
import { getOwnResumeLink, openResumeLink, removeOwnResume, uploadOwnResume } from '../../services/resumeService'
import type { ResumeFile } from '../../types/user'

interface ResumeFileFieldProps {
  file: ResumeFile | null
  onChange: (file: ResumeFile | null) => void
  /** Shown above the buttons (e.g. "Vai junto com esta candidatura."). */
  hint?: string
  inputId?: string
}

type Busy = 'upload' | 'remove' | 'open' | null
type Done = 'attached' | 'replaced' | 'removed' | null

const DONE_TEXT: Record<Exclude<Done, null>, string> = {
  attached: 'Anexado ✓',
  replaced: 'Trocado ✓',
  removed: 'Arquivo removido.',
}

const buttonBase =
  'inline-flex min-h-10 items-center justify-center gap-2 rounded-lg px-4 text-sm font-black transition disabled:cursor-not-allowed disabled:opacity-70'
const secondary = `${buttonBase} border border-slate-300 bg-white text-ink-800 hover:border-gold-500 hover:text-ink-950`
const danger = `${buttonBase} border border-red-200 bg-white text-red-700 hover:bg-red-50`
const spinner = <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" />

// The signed-in candidate's résumé file ("Meu perfil" and the apply panel): attach, open, replace or remove.
// Saved on its own (it does not wait for "Salvar perfil"). Each button shows how it went, right next to it.
export function ResumeFileField({ file, onChange, hint, inputId = 'profile_resume_file' }: ResumeFileFieldProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<Busy>(null)
  const [done, setDone] = useState<Done>(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!done) return
    const timer = window.setTimeout(() => setDone(null), done === 'removed' ? SAVED_MS * 2 : SAVED_MS)
    return () => window.clearTimeout(timer)
  }, [done])

  function pickFile() {
    setError('')
    setDone(null)
    inputRef.current?.click()
  }

  async function handleFile(event: ChangeEvent<HTMLInputElement>) {
    const chosen = event.target.files?.[0]
    event.target.value = '' // choosing the same file again still triggers a change
    if (!chosen) return
    const problem = resumeFileError(chosen)
    if (problem) {
      setError(problem)
      return
    }
    const replacing = Boolean(file)
    setBusy('upload')
    setError('')
    try {
      const saved = await uploadOwnResume(chosen)
      onChange(saved)
      setDone(replacing ? 'replaced' : 'attached')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível enviar o arquivo.')
    } finally {
      setBusy(null)
    }
  }

  async function handleOpen() {
    setBusy('open')
    setError('')
    try {
      openResumeLink(await getOwnResumeLink())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível abrir o arquivo.')
    } finally {
      setBusy(null)
    }
  }

  async function handleRemove() {
    if (!window.confirm('Remover o arquivo do currículo? O link do currículo (se houver) continua.')) return
    setBusy('remove')
    setError('')
    setDone(null)
    try {
      await removeOwnResume()
      onChange(null)
      setDone('removed')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível remover o arquivo.')
    } finally {
      setBusy(null)
    }
  }

  const status = done ? (
    <span role="status" className="text-sm font-bold text-emerald-700">
      {DONE_TEXT[done]}
    </span>
  ) : null

  return (
    <div data-resume-field={inputId} className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 sm:p-4">
      <div>
        <p className="text-sm font-bold text-ink-800">Currículo, arquivo (opcional)</p>
        <p className="mt-0.5 text-xs text-ink-600">{hint ?? `${RESUME_FORMATS_TEXT}. Só você e a equipe AK Talent conseguem abrir.`}</p>
      </div>

      {file ? (
        <div className="grid gap-3">
          <p className="min-w-0 text-sm text-ink-800">
            <span className="block truncate font-bold" title={file.name}>
              {file.name}
            </span>
            <span className="text-xs text-ink-600">
              {resumeTypeLabel(file.type)} · {formatFileSize(file.size)}
              {file.uploaded_by_team ? ' · Anexado pela equipe AK Talent' : ''}
            </span>
          </p>
          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className={secondary} disabled={busy !== null} onClick={() => void handleOpen()}>
              {busy === 'open' ? spinner : null}
              Abrir
            </button>
            <button type="button" className={secondary} disabled={busy !== null} onClick={pickFile}>
              {busy === 'upload' ? spinner : null}
              {busy === 'upload' ? 'Enviando…' : done === 'replaced' ? 'Trocado ✓' : 'Trocar arquivo'}
            </button>
            <button type="button" className={danger} disabled={busy !== null} onClick={() => void handleRemove()}>
              {busy === 'remove' ? spinner : null}
              {busy === 'remove' ? 'Removendo…' : 'Remover'}
            </button>
            {done === 'attached' ? status : null}
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-3">
          <button type="button" className={secondary} disabled={busy !== null} onClick={pickFile}>
            {busy === 'upload' ? spinner : null}
            {busy === 'upload' ? 'Enviando…' : 'Anexar currículo'}
          </button>
          {done === 'removed' ? status : null}
        </div>
      )}
      {error ? (
        <p role="alert" className="text-sm font-semibold text-red-700">
          {error}
        </p>
      ) : null}

      <input id={inputId} ref={inputRef} type="file" accept={RESUME_ACCEPT} className="sr-only" tabIndex={-1} aria-label="Escolher arquivo do currículo" onChange={(event) => void handleFile(event)} />
    </div>
  )
}
