import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { PRIVACY_CONTACT_EMAIL, PRIVACY_POLICY_PATH, PRIVACY_POLICY_VERSION } from '../src/services/privacyPolicy.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

test('privacy policy version matches the version the backend stores with each consent', () => {
  const backend = read('../backend/app/core/privacy.py')
  const match = backend.match(/PRIVACY_POLICY_VERSION = "([^"]+)"/)
  assert.ok(match, 'backend PRIVACY_POLICY_VERSION not found')
  assert.equal(PRIVACY_POLICY_VERSION, match[1])
})

test('privacy page is routed and covers the required topics, with the real company data', () => {
  assert.equal(PRIVACY_POLICY_PATH, '/privacidade')
  assert.match(read('src/routes/AppRoutes.tsx'), /<Route path="\/privacidade" element=\{<PrivacyPage \/>\} \/>/)

  const page = read('src/pages/PrivacyPage.tsx')
  // No placeholder left: no [UPPERCASE TEXT] and no highlighted <mark>/Placeholder component.
  assert.doesNotMatch(page, /\[[A-ZÀ-Ú][A-ZÀ-Ú0-9 _\-/]*\]/)
  assert.doesNotMatch(page, /Placeholder|<mark|bg-amber-100/)
  for (const fact of [
    'AK Talent (63.263.799 PATRIC CECILIO), Microempreendedor Individual',
    '63.263.799/0001-29',
    'até 24 meses após o encerramento do último',
    'pelo prazo exigido',
    'obrigações legais e fiscais',
  ]) {
    assert.ok(page.includes(fact), `missing ${fact}`)
  }
  assert.equal(PRIVACY_CONTACT_EMAIL, 'contato@aktalent.com.br')
  assert.match(page, /href=\{`mailto:\$\{PRIVACY_CONTACT_EMAIL\}`\}/)
  for (const topic of [
    'Quais dados coletamos',
    'Para que usamos seus dados',
    'Com quem compartilhamos',
    'Empresas clientes',
    'AppIntelli',
    'OpenAI',
    // AI only drafts the summary for the client: professional data only, reviewed and approved by a person.
    '<strong>Inteligência artificial como apoio:</strong>',
    'sem telefone, e-mail, endereço, documentos e dados pessoais',
    'Currículos em foto ou escaneados não são enviados',
    'A IA não toma nenhuma decisão sobre você',
    'registrado quem aprovou',
    // "Versão AK Talent": professional data only; the full image only when the team chooses, and logged.
    '<strong>Currículo na versão AK Talent:</strong>',
    'Seu nome vem do nosso cadastro e não é enviado à IA.',
    'cada envio fica registrado',
    'Por quanto tempo guardamos',
    'Seus direitos',
    'Como exercer seus direitos',
    'Quem entra com o Google',
    'Continuar com o Google',
    // The client no longer uses the system: AK sends the report (data, CV and opinion).
    // Finalists go to the client by a restricted link: name, approved summary, opinion, checked résumé; no contacts.
    'por um link de acesso restrito, sem login',
    'o resumo profissional aprovado pela nossa equipe',
    '<strong>Seu telefone, e-mail e endereço não aparecem no link.</strong>',
    'registra os acessos e as',
    'tomada por pessoas da empresa, e a AK Talent combina com você os próximos passos',
    'WhatsApp (Meta)',
    'Esses dados são cadastrados pela equipe AK Talent',
    // Visit statistics from Vercel: no cookies, no visitor identification.
    '<strong>Estatísticas de visitas:</strong> usamos as estatísticas de visitas da Vercel (Vercel Web Analytics)',
    'Elas não usam cookies e não identificam quem visita',
    '<strong>Vercel Web Analytics:</strong>',
    // Résumé files in Cloudflare R2: where, international transfer, who, how long, how to delete.
    'Currículo em arquivo',
    '<strong>Cloudflare:</strong>',
    '<strong>Transferência internacional:</strong> a Cloudflare pode guardar o arquivo em servidores fora do Brasil',
    // The team may attach the file for the candidate (panel), recording who did it.
    '<strong>Currículo anexado pela equipe:</strong>',
    'Fica registrado quem da equipe anexou',
    '<strong>Quem acessa:</strong> você',
    '<strong>Por quanto tempo:</strong>',
    '<strong>Como excluir:</strong>',
    'link temporário, válido por 5 minutos',
  ]) {
    assert.ok(page.includes(topic), `missing topic ${topic}`)
  }
  assert.match(page, /recrutadora\s+da AK Talent responsável por uma vaga em que você se candidatou/)
  assert.doesNotMatch(page, /Google Analytics|Preferências de cookies|aviso de\s+cookies/)
})

test('footer, public application and sign-up link to the privacy policy', () => {
  assert.match(read('src/components/Footer.tsx'), /href="\/privacidade"/)

  const jobDetail = read('src/pages/JobDetailPage.tsx')
  assert.match(jobDetail, /href=\{PRIVACY_POLICY_PATH\}/)
  assert.match(jobDetail, /id="application_privacy"/)

  const register = read('src/pages/RegisterPage.tsx')
  assert.match(register, /href=\{PRIVACY_POLICY_PATH\}/)
  assert.match(register, /privacy_accepted: privacyAccepted/)
  assert.match(register, /if \(!privacyAccepted\) \{/)
  assert.ok(register.indexOf('if (!privacyAccepted)') < register.indexOf('await registerUser('))
})
