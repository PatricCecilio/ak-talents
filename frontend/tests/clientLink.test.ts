import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { whatsappShareLink } from '../src/services/clientLinkFormat.ts'
import { OTHER_REASON, decisionProblem } from '../src/services/presentationFormat.ts'
import { isPublicPage, publicPagesOnly } from '../src/services/webAnalytics.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

test('decision form: a reason to reject, a text with "Outro motivo"; approving needs nothing', () => {
  assert.equal(decisionProblem('approve', '', ''), null)
  assert.equal(decisionProblem('reject', '', ''), 'Escolha o motivo da recusa.')
  assert.equal(decisionProblem('reject', OTHER_REASON, '  '), 'Escreva o motivo.')
  assert.equal(decisionProblem('approve', OTHER_REASON, ''), 'Escreva o motivo.')
  assert.equal(decisionProblem('reject', 'Vaga já preenchida', ''), null)
})

test('WhatsApp message carries the link and the validity, encoded', () => {
  const url = 'https://www.aktalent.com.br/apresentacao/abc_DEF-123'
  const link = whatsappShareLink('Atendente de Loja', url, '2026-12-15T12:00:00Z')
  assert.ok(link.startsWith('https://wa.me/?text='))
  const text = decodeURIComponent(link.split('text=')[1])
  assert.ok(text.includes(url))
  assert.ok(text.includes('Atendente de Loja'))
  assert.match(text, /O link vale até \d{2}\/12\/2026\./)
})

test('the presentation link (token in the path) is never sent to Vercel Analytics, indexed or cached', () => {
  assert.equal(isPublicPage('/apresentacao/abc_DEF-123'), false)
  assert.equal(publicPagesOnly({ type: 'pageview', url: 'https://www.aktalent.com.br/apresentacao/abc_DEF-123' }), null)
  const vercel = JSON.parse(read('vercel.json')) as { headers: Array<{ source: string; headers: Array<{ key: string; value: string }> }> }
  const rule = vercel.headers.find((item) => item.source === '/apresentacao/:path*')
  assert.ok(rule)
  const headers = Object.fromEntries(rule.headers.map((item) => [item.key, item.value]))
  assert.deepEqual(headers, { 'X-Robots-Tag': 'noindex, nofollow', 'Referrer-Policy': 'no-referrer', 'Cache-Control': 'no-store' })
  const routes = read('src/routes/AppRoutes.tsx')
  // Outside MainLayout: no site header, no chat, no menu.
  assert.ok(routes.indexOf('path="/apresentacao/:token"') < routes.indexOf('<Route element={<MainLayout />}>'))
  const page = read('src/pages/PresentationPage.tsx')
  assert.match(page, /meta\.content = 'noindex, nofollow'/)
  assert.match(page, /referrer\.content = 'no-referrer'/)
})

test('client page: name, summary, opinion and résumé; approve/reject with a reason; never contacts', () => {
  const page = read('src/pages/PresentationPage.tsx')
  for (const text of ['Finalistas para a vaga', 'Resumo profissional', 'Parecer da AK Talent', 'Ver currículo', 'Aprovar', 'Reprovar', 'Confirmar recusa', 'Para mudar, fale com a AK Talent']) {
    assert.ok(page.includes(text), text)
  }
  assert.doesNotMatch(page, /\.phone|\.email|candidate\.city|neighborhood/)
  const service = read('src/services/presentationService.ts')
  // No login token is ever sent on this page.
  assert.equal((service.match(/auth: false/g) ?? []).length, 3)
})

test('panel: "Link para o cliente" on the job, résumé for the client on the application, notices bell', () => {
  const job = read('src/panel/JobPage.tsx')
  assert.match(job, /Link para o cliente/)
  assert.match(job, /<ClientLinkPanel jobId=\{job\.id\} jobTitle=\{job\.title\} \/>/)
  const panel = read('src/panel/ClientLinkPanel.tsx')
  for (const text of ['Gerar link para o cliente', 'Copiar', 'Enviar no WhatsApp', 'Desativar link', 'Acessos e decisões', 'o endereço completo só aparece agora', 'O link atual vai parar de funcionar']) {
    assert.ok(panel.includes(text), text)
  }
  const resume = read('src/panel/ClientResumeCard.tsx')
  assert.match(resume, /Conferi o arquivo enviado: não tem telefone, e-mail nem endereço\./)
  // The automatic check (same detector as the AI summary) blocks "Conferi" when it finds contacts.
  assert.match(resume, /checkClientResume\(applicationId\)/)
  assert.match(resume, /const blocked = check\?\.status === 'contacts'/)
  assert.match(resume, /disabled=\{blocked \|\| checking\}/)
  assert.match(resume, /disabled=\{!checked \|\| blocked \|\| checking \|\| action\.state === 'saving'\}/)
  assert.match(read('src/services/clientLinkService.ts'), /client-resume\/check/)
  assert.match(resume, /Anexar versão sem contatos/)
  assert.match(read('src/panel/PanelLayout.tsx'), /<NotificationsBell \/>/)
  assert.match(read('src/panel/ApplicationPage.tsx'), /client_link: 'Cliente, pelo link de apresentação'/)
})
