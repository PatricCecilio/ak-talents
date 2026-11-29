// Résumé file rules on the site (the API checks the real file type again). Pure helpers: no runtime imports,
// so the tests load this file directly.

export const RESUME_MAX_BYTES = 5 * 1024 * 1024
export const RESUME_ACCEPT = '.pdf,.doc,.docx,.jpg,.jpeg,.png,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document,image/jpeg,image/png'
export const RESUME_FORMATS_TEXT = 'PDF, DOC, DOCX, JPG ou PNG, até 5 MB'

const EXTENSIONS = ['pdf', 'doc', 'docx', 'jpg', 'jpeg', 'png']

const TYPE_LABELS: Record<string, string> = { pdf: 'PDF', doc: 'Word', docx: 'Word', jpg: 'Foto', png: 'Foto' }

/** Message to show before sending, or '' when the file can go (the API still checks what it really is). */
export function resumeFileError(file: { name: string; size: number }): string {
  const extension = file.name.includes('.') ? file.name.split('.').pop()!.toLowerCase() : ''
  if (!EXTENSIONS.includes(extension)) return 'Envie o currículo em PDF, DOC, DOCX, JPG ou PNG.'
  if (file.size <= 0) return 'O arquivo está vazio. Confira e envie de novo.'
  if (file.size > RESUME_MAX_BYTES) return 'O arquivo passa de 5 MB. Envie um arquivo menor.'
  return ''
}

export function formatFileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

export function resumeTypeLabel(type: string): string {
  return TYPE_LABELS[type] ?? 'Arquivo'
}

/** Panel: "Enviado pelo candidato · 12/11/2026" or "Anexado por Rita Lima · 12/11/2026". */
export function resumeOrigin(file: { uploaded_by_team?: boolean; uploaded_by_name?: string | null; uploaded_at?: string | null }): string {
  const who = file.uploaded_by_team ? `Anexado por ${file.uploaded_by_name || 'equipe AK Talent'}` : 'Enviado pelo candidato'
  return file.uploaded_at ? `${who} · ${new Date(file.uploaded_at).toLocaleDateString('pt-BR')}` : who
}

export const UPLOAD_NETWORK_ERROR = 'Não foi possível enviar o arquivo. Confira sua internet e tente de novo.'
