import type { Job } from '../types/user'
import { AREA_OPTIONS, LEVEL_OPTIONS, WORKLOAD_OPTIONS, optionLabel } from './jobOptions.ts'

const WORK_MODE_LABELS: Record<string, string> = {
  remote: 'Remoto',
  hybrid: 'Híbrido',
  onsite: 'Presencial',
}

/** Human label for the API work mode (remote/hybrid/onsite); unknown values pass through. */
export function formatWorkMode(workMode: string | null | undefined): string {
  if (!workMode) return ''
  return WORK_MODE_LABELS[workMode.toLowerCase()] ?? workMode
}

export const CONTRACT_TYPE_OPTIONS = [
  { value: 'clt', label: 'CLT' },
  { value: 'temporary', label: 'Temporário' },
  { value: 'internship', label: 'Estágio' },
  { value: 'pj', label: 'PJ' },
  { value: 'apprentice', label: 'Jovem aprendiz' },
] as const

export function formatContractType(contractType: string | null | undefined): string {
  if (!contractType) return ''
  return CONTRACT_TYPE_OPTIONS.find((option) => option.value === contractType)?.label ?? contractType
}

export function formatOpenings(openings: number | null | undefined): string {
  if (!openings) return ''
  return openings === 1 ? '1 vaga' : `${openings} vagas`
}

const JOB_STATUS_LABELS: Record<string, string> = {
  draft: 'Rascunho',
  pending: 'Aguardando aprovação',
  approved: 'Publicada',
  hidden: 'Oculta',
  closed: 'Encerrada',
  archived: 'Arquivada',
}

const COMPANY_STATUS_LABELS: Record<string, string> = {
  pending: 'Aguardando aprovação',
  approved: 'Aprovada',
  blocked: 'Bloqueada',
}

/** Portuguese label for a company account status (admin panel). */
export function formatCompanyStatus(status: string | null | undefined): string {
  if (!status) return ''
  return COMPANY_STATUS_LABELS[status] ?? status
}

/** Portuguese label for a job moderation status shown to the company. */
export function formatJobStatus(status: string | null | undefined): string {
  if (!status) return ''
  return JOB_STATUS_LABELS[status] ?? status
}

export function formatSalary(job: Pick<Job, 'salary_min' | 'salary_max'>): string {
  if (job.salary_min && job.salary_max && job.salary_min === job.salary_max) {
    return `R$ ${job.salary_min.toLocaleString('pt-BR')}`
  }

  if (job.salary_min && job.salary_max) {
    return `R$ ${job.salary_min.toLocaleString('pt-BR')} - R$ ${job.salary_max.toLocaleString('pt-BR')}`
  }

  if (job.salary_min) {
    return `A partir de R$ ${job.salary_min.toLocaleString('pt-BR')}`
  }

  if (job.salary_max) {
    return `Até R$ ${job.salary_max.toLocaleString('pt-BR')}`
  }

  return ''
}

export interface JobHighlight {
  label: string
  value: string
}

/** What candidates want to know first, in this order; only the fields the company filled in. */
export function jobHighlights(
  job: Pick<Job, 'salary_min' | 'salary_max' | 'contract_type' | 'schedule' | 'work_mode' | 'openings' | 'benefits'> &
    Partial<Pick<Job, 'area' | 'level' | 'workload' | 'pcd' | 'valid_through'>>,
): JobHighlight[] {
  const items: JobHighlight[] = [
    { label: 'Salário', value: formatSalary(job) },
    { label: 'Contrato', value: formatContractType(job.contract_type) },
    { label: 'Horário ou escala', value: job.schedule?.trim() ?? '' },
    { label: 'Modelo', value: formatWorkMode(job.work_mode) },
    { label: 'Vagas', value: formatOpenings(job.openings) },
    { label: 'Área', value: optionLabel(AREA_OPTIONS, job.area) },
    { label: 'Nível', value: optionLabel(LEVEL_OPTIONS, job.level) },
    { label: 'Jornada', value: optionLabel(WORKLOAD_OPTIONS, job.workload) },
    { label: 'PCD', value: job.pcd ? 'Vaga para pessoas com deficiência' : '' },
    { label: 'Inscrições até', value: job.valid_through ? job.valid_through.split('-').reverse().join('/') : '' },
    { label: 'Benefícios', value: job.benefits?.trim() ?? '' },
  ]
  return items.filter((item) => item.value)
}
