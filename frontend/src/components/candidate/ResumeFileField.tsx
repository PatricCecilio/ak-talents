import type { ChangeEvent } from 'react'
import { useRef, useState } from 'react'
import { Alert, Button } from '../ui'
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

// The signed-in candidate's résumé file ("Meu perfil" and the apply panel): attach, open, replace or remove.
// Saved on its own (it does not wait for "Salvar perfil").
export function ResumeFileField({ file, onChange, hint, inputId = 'profile_resume_file' }: ResumeFileFieldProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  const [busy, setBusy] = useState<Busy>(null)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')

  function pickFile() {
    setError('')
    setNotice('')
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
    setBusy('upload')
    setError('')
    setNotice('')
    try {
      const saved = await uploadOwnResume(chosen)
      onChange(saved)
      setNotice(file ? 'Currículo trocado. O arquivo anterior foi apagado.' : 'Currículo anexado.')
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
    setNotice('')
    try {
      await removeOwnResume()
      onChange(null)
      setNotice('Arquivo removido.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível remover o arquivo.')
    } finally {
      setBusy(null)
    }
  }

  return (
    <div className="grid gap-3 rounded-lg border border-slate-200 bg-slate-50 p-4">
      <div>
        <p className="text-sm font-bold text-ink-800">Currículo, arquivo (opcional)</p>
        <p className="mt-1 text-xs text-ink-600">{hint ?? `${RESUME_FORMATS_TEXT}. Só você e a equipe AK Talent conseguem abrir.`}</p>
      </div>

      {error ? <Alert tone="error">{error}</Alert> : null}
      {notice ? <Alert tone="success">{notice}</Alert> : null}

      {file ? (
        <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <p className="min-w-0 text-sm text-ink-800">
            <span className="block truncate font-bold" title={file.name}>
              {file.name}
            </span>
            <span className="text-xs text-ink-600">
              {resumeTypeLabel(file.type)} · {formatFileSize(file.size)}
              {file.uploaded_by_team ? ' · Anexado pela equipe AK Talent' : ''}
            </span>
          </p>
          <div className="flex flex-wrap gap-2">
            <Button type="button" variant="secondary" isLoading={busy === 'open'} disabled={busy !== null} onClick={() => void handleOpen()}>
              Abrir
            </Button>
            <Button type="button" variant="secondary" isLoading={busy === 'upload'} disabled={busy !== null} onClick={pickFile}>
              Trocar arquivo
            </Button>
            <Button type="button" variant="danger" isLoading={busy === 'remove'} disabled={busy !== null} onClick={() => void handleRemove()}>
              Remover
            </Button>
          </div>
        </div>
      ) : (
        <Button type="button" variant="secondary" className="w-fit" isLoading={busy === 'upload'} disabled={busy !== null} onClick={pickFile}>
          {busy === 'upload' ? 'Enviando...' : 'Anexar currículo'}
        </Button>
      )}

      <input id={inputId} ref={inputRef} type="file" accept={RESUME_ACCEPT} className="sr-only" tabIndex={-1} aria-label="Escolher arquivo do currículo" onChange={(event) => void handleFile(event)} />
    </div>
  )
}
