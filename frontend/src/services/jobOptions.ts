// Fixed options of the job fields (filters on /vagas, the job form and Google Jobs). Values must match
// backend/app/core/job_options.py (a test keeps them in sync). No imports: the tests load this file.

export interface Option {
  value: string
  label: string
}

export const AREA_OPTIONS: Option[] = [
  { value: 'administrativo', label: 'Administrativo' },
  { value: 'atendimento', label: 'Atendimento e telemarketing' },
  { value: 'comercial', label: 'Comercial e vendas' },
  { value: 'varejo', label: 'Varejo e lojas' },
  { value: 'logistica', label: 'Logística e transporte' },
  { value: 'producao', label: 'Produção e indústria' },
  { value: 'alimentacao', label: 'Alimentação e gastronomia' },
  { value: 'saude', label: 'Saúde' },
  { value: 'financeiro', label: 'Financeiro e contábil' },
  { value: 'rh', label: 'Recursos humanos' },
  { value: 'ti', label: 'Tecnologia' },
  { value: 'limpeza', label: 'Limpeza e conservação' },
  { value: 'seguranca', label: 'Segurança' },
  { value: 'educacao', label: 'Educação' },
  { value: 'construcao', label: 'Construção e manutenção' },
  { value: 'outros', label: 'Outras áreas' },
]

export const LEVEL_OPTIONS: Option[] = [
  { value: 'operacional', label: 'Operacional' },
  { value: 'auxiliar', label: 'Auxiliar' },
  { value: 'assistente', label: 'Assistente' },
  { value: 'tecnico', label: 'Técnico' },
  { value: 'analista', label: 'Analista' },
  { value: 'especialista', label: 'Especialista' },
  { value: 'supervisao', label: 'Supervisão e coordenação' },
  { value: 'gerencia', label: 'Gerência' },
]

export const WORKLOAD_OPTIONS: Option[] = [
  { value: 'integral', label: 'Período integral' },
  { value: 'meio_periodo', label: 'Meio período' },
  { value: 'escala', label: 'Escala (6x1, 12x36…)' },
  { value: 'noturno', label: 'Noturno' },
  { value: 'flexivel', label: 'Horário flexível' },
]

export const WORK_MODE_OPTIONS: Option[] = [
  { value: 'onsite', label: 'Presencial' },
  { value: 'hybrid', label: 'Híbrido' },
  { value: 'remote', label: 'Remoto' },
]

export const CONTRACT_OPTIONS: Option[] = [
  { value: 'clt', label: 'CLT' },
  { value: 'pj', label: 'PJ' },
  { value: 'internship', label: 'Estágio' },
  { value: 'temporary', label: 'Temporário' },
  { value: 'apprentice', label: 'Jovem aprendiz' },
]

export const STATE_OPTIONS = [
  'AC', 'AL', 'AP', 'AM', 'BA', 'CE', 'DF', 'ES', 'GO', 'MA', 'MT', 'MS', 'MG', 'PA', 'PB', 'PR',
  'PE', 'PI', 'RJ', 'RN', 'RS', 'RO', 'RR', 'SC', 'SP', 'SE', 'TO',
]

export function optionLabel(options: Option[], value: string | null | undefined): string {
  if (!value) return ''
  return options.find((option) => option.value === value)?.label ?? value
}
