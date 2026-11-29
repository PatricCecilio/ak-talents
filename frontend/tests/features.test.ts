import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import { FEATURES_OFF, toPublicFeatures } from '../src/services/featureFlags.ts'

const root = new URL('../', import.meta.url)
const read = (path: string) => readFileSync(new URL(path, root), 'utf8')

test('optional features are off unless the API says true', () => {
  assert.deepEqual(FEATURES_OFF, { password_reset: false, resume_upload: false, screening: false })
  assert.deepEqual(toPublicFeatures({ password_reset: true, resume_upload: true, screening: true }), {
    password_reset: true,
    resume_upload: true,
    screening: true,
  })
  assert.deepEqual(toPublicFeatures({ password_reset: true, resume_upload: true }), { password_reset: true, resume_upload: true, screening: false })
  assert.deepEqual(toPublicFeatures({ password_reset: 'true', resume_upload: 1 }), FEATURES_OFF)
  assert.deepEqual(toPublicFeatures(null), FEATURES_OFF)
  assert.deepEqual(toPublicFeatures('erro'), FEATURES_OFF)
  // A failed request counts as off and is retried later.
  const hook = read('src/hooks/useFeatures.ts')
  assert.match(hook, /'\/public\/features'/)
  assert.match(hook, /return FEATURES_OFF/)
})

test('without Resend the "Esqueci minha senha" link is hidden and its page explains', () => {
  const login = read('src/pages/LoginDoorPage.tsx')
  assert.match(login, /passwordResetOn && forgotPasswordLink\(door\)/)
  const page = read('src/pages/ForgotPasswordPage.tsx')
  assert.match(page, /features\.loaded && !features\.password_reset/)
  assert.match(page, /ainda não está disponível/)
})

test('screening questions off: no job tab and no answers in the panel (the form skips them via the API)', () => {
  const job = read('src/panel/JobPage.tsx')
  assert.match(job, /\.filter\(\(\[value\]\) => value !== 'triagem' \|\| screeningOn\)/)
  assert.match(job, /tab === 'triagem' && screeningOn \? <ScreeningEditor/)
  const application = read('src/panel/ApplicationPage.tsx')
  assert.match(application, /\{screeningOn \? \(\s*<div[^>]*>\s*<Section title="Triagem">/)
})
