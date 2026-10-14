import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { backToLogin, forgotPasswordLink, newPasswordError, safeLoginPath, tokenFromHash } from '../src/services/passwordReset.ts'
import { isPublicPage } from '../src/services/webAnalytics.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

test('"Esqueci minha senha" on the candidate, admin and recruiter logins (not on the closed company door)', () => {
  assert.equal(forgotPasswordLink('candidato'), '/esqueci-senha?acesso=candidato')
  assert.equal(forgotPasswordLink('equipe'), '/esqueci-senha?acesso=equipe')
  assert.equal(forgotPasswordLink('recrutamento'), '/esqueci-senha?acesso=recrutamento')
  assert.equal(forgotPasswordLink('empresa'), null)
  assert.equal(backToLogin('equipe'), '/equipe')
  assert.equal(backToLogin('qualquer'), '/entrar')
  assert.match(read('src/pages/LoginDoorPage.tsx'), /Esqueci minha senha/)
})

test('the link token comes in the "#" part, is validated and leaves the address bar', () => {
  const token = 'a'.repeat(43)
  assert.equal(tokenFromHash(`#token=${token}`), token)
  assert.equal(tokenFromHash('#token=curto'), null)
  assert.equal(tokenFromHash('#token=<script>alert(1)</script>xxxxxxxxxxxx'), null)
  assert.equal(tokenFromHash(''), null)
  const page = read('src/pages/ResetPasswordPage.tsx')
  assert.match(page, /useState\(\(\) => tokenFromHash\(window\.location\.hash\)\)/)
  assert.match(page, /window\.history\.replaceState\(window\.history\.state, '', window\.location\.pathname\)/)
  // Neither page is counted by the analytics.
  assert.equal(isPublicPage('/redefinir-senha'), false)
  assert.equal(isPublicPage('/esqueci-senha'), false)
  for (const path of ['src/pages/ResetPasswordPage.tsx', 'src/pages/ForgotPasswordPage.tsx']) {
    assert.match(read(path), /<meta name="robots" content="noindex, nofollow" \/>/, path)
  }
})

test('new password: minimum and confirmation; afterwards only a known login page', () => {
  assert.equal(newPasswordError('1234567', '1234567'), 'A senha precisa ter pelo menos 8 caracteres.')
  assert.equal(newPasswordError('senha-nova-1', 'senha-nova-2'), 'As duas senhas não são iguais.')
  assert.equal(newPasswordError('senha-nova-1', 'senha-nova-1'), '')
  assert.equal(safeLoginPath('/recrutamento'), '/recrutamento')
  assert.equal(safeLoginPath('https://outro.site'), '/entrar')
  assert.equal(safeLoginPath(undefined), '/entrar')
})

test('routes and API calls', () => {
  const routes = read('src/routes/AppRoutes.tsx')
  assert.match(routes, /path="\/esqueci-senha" element=\{<ForgotPasswordPage \/>\}/)
  assert.match(routes, /path="\/redefinir-senha" element=\{<ResetPasswordPage \/>\}/)
  const auth = read('src/services/authService.ts')
  assert.match(auth, /'\/auth\/password\/forgot', \{ method: 'POST', body: \{ email \}, auth: false \}/)
  assert.match(auth, /'\/auth\/password\/reset', \{ method: 'POST', body: \{ token, password \}, auth: false \}/)
  assert.match(read('src/pages/PrivacyPage.tsx'), /<strong>Resend:<\/strong>/)
})
