// JobPosting (schema.org) for Google Jobs, built from what the job page shows (Google requires the markup to match
// the visible page). No imports: the tests load this file.

export interface PostingJob {
  id: number
  slug: string
  title: string
  description: string
  requirements?: string | null
  benefits?: string | null
  salary_min?: number | null
  salary_max?: number | null
  city?: string | null
  state?: string | null
  work_mode?: string | null
  contract_type?: string | null
  workload?: string | null
  valid_through?: string | null
  published_at?: string | null
  created_at: string
  company_name?: string | null
}

export const REMOTE_NOTE = 'Trabalho 100% remoto, para quem mora no Brasil.'

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}

function paragraph(text: string): string {
  return `<p>${escapeHtml(text.trim()).replace(/\r?\n/g, '<br>')}</p>`
}

/** Google employmentType values (case-sensitive), from the contract type and the workload. */
export function employmentTypes(job: Pick<PostingJob, 'contract_type' | 'workload'>): string[] {
  const types = new Set<string>()
  if (job.workload === 'integral') types.add('FULL_TIME')
  if (job.workload === 'meio_periodo') types.add('PART_TIME')
  if (job.contract_type === 'temporary') types.add('TEMPORARY')
  if (job.contract_type === 'internship' || job.contract_type === 'apprentice') types.add('INTERN')
  if (job.contract_type === 'pj') types.add('CONTRACTOR')
  return [...types]
}

function isoDate(value: string): string {
  return new Date(value).toISOString().slice(0, 10)
}

/**
 * hiringOrganization follows Google's rule for staffing agencies: the hiring company's name when the job shows it,
 * otherwise "confidential" (AK Talent recruits on behalf of a client that is not disclosed).
 */
export function buildJobPosting(job: PostingJob, siteOrigin: string): Record<string, unknown> {
  const remote = job.work_mode === 'remote'
  const description = [
    paragraph(job.description),
    job.requirements?.trim() ? `<p><strong>Requisitos</strong></p>${paragraph(job.requirements)}` : '',
    job.benefits?.trim() ? `<p><strong>Benefícios</strong></p>${paragraph(job.benefits)}` : '',
    remote ? `<p>${REMOTE_NOTE}</p>` : '',
  ].join('')

  const posting: Record<string, unknown> = {
    '@context': 'https://schema.org/',
    '@type': 'JobPosting',
    title: job.title,
    description,
    datePosted: isoDate(job.published_at || job.created_at),
    hiringOrganization: { '@type': 'Organization', name: job.company_name?.trim() || 'confidential' },
    identifier: { '@type': 'PropertyValue', name: 'AK Talent', value: String(job.id) },
    directApply: true,
    url: `${siteOrigin.replace(/\/$/, '')}/vagas/${job.slug}`,
  }
  // Last day accepted, until the end of that day in Brasília.
  if (job.valid_through) posting.validThrough = `${job.valid_through}T23:59:59-03:00`
  const types = employmentTypes(job)
  if (types.length) posting.employmentType = types.length === 1 ? types[0] : types

  if (job.city) {
    posting.jobLocation = {
      '@type': 'Place',
      address: {
        '@type': 'PostalAddress',
        addressLocality: job.city,
        ...(job.state ? { addressRegion: job.state } : {}),
        addressCountry: 'BR',
      },
    }
  }
  if (remote) {
    posting.jobLocationType = 'TELECOMMUTE'
    posting.applicantLocationRequirements = { '@type': 'Country', name: 'Brasil' }
  }

  const low = job.salary_min ?? job.salary_max
  const high = job.salary_max ?? job.salary_min
  if (low !== null && low !== undefined && high !== null && high !== undefined) {
    posting.baseSalary = {
      '@type': 'MonetaryAmount',
      currency: 'BRL',
      value: low === high ? { '@type': 'QuantitativeValue', value: low, unitText: 'MONTH' } : { '@type': 'QuantitativeValue', minValue: low, maxValue: high, unitText: 'MONTH' },
    }
  }
  return posting
}

/** Google needs a place (city) or a fully remote job to show it; without both, no markup is added. */
export function canPublishPosting(job: Pick<PostingJob, 'city' | 'work_mode'>): boolean {
  return Boolean(job.city) || job.work_mode === 'remote'
}
