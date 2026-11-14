import { useState } from 'react'
import { apiRequest } from '../services/api'
import { formatFileSize, resumeTypeLabel } from '../services/resumeFile'
import { openResumeLink } from '../services/resumeService'
import type { ResumeFile, ResumeLink } from '../types/user'
import { panelFocus } from './panelStyles'

interface ViewResumeButtonProps {
  file: ResumeFile | null | undefined
  /** Same access rule as the page the button is on (the application page or the candidate profile). */
  source: { kind: 'application'; id: number } | { kind: 'candidate'; id: number }
}

// "Ver currículo": asks the API for a 5-minute link right now and downloads the file (no stored or public URL).
export function ViewResumeButton({ file, source }: ViewResumeButtonProps) {
  const [isOpening, setIsOpening] = useState(false)
  const [error, setError] = useState('')
  if (!file) return null

  async function open() {
    setIsOpening(true)
    setError('')
    try {
      const path = source.kind === 'application' ? `/panel/applications/${source.id}/resume/link` : `/panel/candidates/${source.id}/resume/link`
      openResumeLink(await apiRequest<ResumeLink>(path))
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Não foi possível abrir o currículo.')
    } finally {
      setIsOpening(false)
    }
  }

  return (
    <div className="grid gap-1">
      <button
        type="button"
        onClick={() => void open()}
        disabled={isOpening}
        className={`inline-flex min-h-10 w-fit items-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-bold text-ink-950 transition hover:border-gold-500 disabled:cursor-wait disabled:opacity-70 ${panelFocus}`}
      >
        {isOpening ? 'Abrindo...' : 'Ver currículo'}
      </button>
      <p className="text-xs text-ink-600">
        <span className="break-all">{file.name}</span> · {resumeTypeLabel(file.type)} · {formatFileSize(file.size)}
      </p>
      {error ? <p className="text-xs font-semibold text-red-700">{error}</p> : null}
    </div>
  )
}
