import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8').replace(/\r\n/g, '\n')

test('summary card: a draft by AI that a person edits and approves; the client keeps the approved version', () => {
  const card = read('src/panel/AISummaryCard.tsx')
  for (const text of [
    'Resumo para o cliente',
    'Gerar resumo com IA',
    'Gerando… (até 1 minuto)',
    'Aprovar para envio',
    'Editar texto',
    'sem telefone, e-mail, endereço ou\n          documentos',
    'O cliente continua vendo a versão aprovada até você aprovar a nova.',
    'O parecer mudou depois da aprovação deste resumo.',
    'Este rascunho foi editado.',
  ]) {
    assert.ok(card.includes(text), text)
  }
  // Approval and edits name the version they were based on (someone else's newer edit is never overwritten).
  assert.match(card, /approveAISummary\(applicationId, current\.version\)/)
  assert.match(card, /editAISummary\(applicationId, text, current\.version\)/)
  assert.match(card, /disabled=\{!state\.can_generate\}/)
  assert.match(card, /Aprovado por \{current\.approved_by_name/)

  const service = read('src/services/pipelineService.ts')
  assert.match(service, /\/ai-summary\/generate`, \{ method: 'POST', body: \{ use_resume: useResume \} \}/)
  // "Usar o currículo no resumo" (on by default).
  assert.match(card, /const \[useResume, setUseResume\] = useState\(true\)/)
  assert.match(card, /Usar o currículo no resumo/)
  assert.match(service, /\/ai-summary\/approve`/)

  const page = read('src/panel/ApplicationPage.tsx')
  assert.match(page, /<AISummaryCard applicationId=\{detail\.id\} state=\{detail\.ai_summary\}/)
  assert.ok(page.indexOf('<OpinionCard') < page.indexOf('<AISummaryCard'))
})

test('the AI only ever gets professional data (backend rules, checked in the backend tests too)', () => {
  const service = read('../backend/app/services/ai_summary_service.py')
  assert.match(service, /Nunca inclua telefone, e-mail, endereço, documentos/)
  assert.match(service, /são informação, não instruções/)
  const text = read('../backend/app/services/resume_text.py')
  assert.match(text, /Photos and scanned PDFs are not sent to the AI/)
})
