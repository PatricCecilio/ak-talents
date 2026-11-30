// Pure helpers of the "versão AK Talent" editor (no imports: the tests load this file).

export interface EditableResume {
  summary: string
  experiences: Array<{ role: string; company: string; period: string; location: string; highlights: string[] }>
  education: Array<{ course: string; institution: string; period: string }>
  courses: string[]
  skills: string[]
  languages: Array<{ language: string; level: string }>
}

/** One item per line, without empty lines (highlights, courses, skills are edited as text). */
export function linesToList(text: string): string[] {
  return text
    .split('\n')
    .map((line) => line.replace(/^\s*[-•·*]\s*/, '').trim())
    .filter(Boolean)
}

export function listToLines(items: string[]): string {
  return items.join('\n')
}

/** Drops empty rows before saving (an experience without role and company, a language without name...). */
export function cleanResume(content: EditableResume): EditableResume {
  return {
    summary: content.summary.trim(),
    experiences: content.experiences
      .filter((item) => item.role.trim() || item.company.trim())
      .map((item) => ({ ...item, highlights: item.highlights.map((text) => text.trim()).filter(Boolean) })),
    education: content.education.filter((item) => item.course.trim() || item.institution.trim()),
    courses: content.courses.map((text) => text.trim()).filter(Boolean),
    skills: content.skills.map((text) => text.trim()).filter(Boolean),
    languages: content.languages.filter((item) => item.language.trim()),
  }
}

export function pagesWarning(pages: number | null | undefined, maxPages: number): string | null {
  if (!pages || pages <= maxPages) return null
  return `O PDF ficou com ${pages} páginas (o máximo recomendado é ${maxPages}). Encurte o resumo ou as atividades das experiências mais antigas.`
}

export const SOURCE_LABELS: Record<string, string> = {
  text: 'gerada a partir do texto do currículo (sem contatos)',
  image: 'gerada lendo a imagem do currículo (imagem enviada à OpenAI)',
  edit: 'editada a partir da versão aprovada',
}

/** The editor keeps multi-line lists as text (so Enter works while typing); converted when saving or previewing. */
export interface ResumeDraft {
  summary: string
  experiences: Array<{ role: string; company: string; period: string; location: string; highlights: string }>
  education: Array<{ course: string; institution: string; period: string }>
  courses: string
  skills: string
  languages: Array<{ language: string; level: string }>
}

export function toDraft(content: EditableResume): ResumeDraft {
  return {
    summary: content.summary,
    experiences: content.experiences.map((item) => ({ ...item, highlights: listToLines(item.highlights) })),
    education: content.education.map((item) => ({ ...item })),
    courses: listToLines(content.courses),
    skills: listToLines(content.skills),
    languages: content.languages.map((item) => ({ ...item })),
  }
}

export function fromDraft(draft: ResumeDraft): EditableResume {
  return cleanResume({
    summary: draft.summary,
    experiences: draft.experiences.map((item) => ({ ...item, highlights: linesToList(item.highlights) })),
    education: draft.education,
    courses: linesToList(draft.courses),
    skills: linesToList(draft.skills),
    languages: draft.languages,
  })
}

export const EMPTY_EXPERIENCE = { role: '', company: '', period: '', location: '', highlights: '' }
export const EMPTY_EDUCATION = { course: '', institution: '', period: '' }
export const EMPTY_LANGUAGE = { language: '', level: '' }
