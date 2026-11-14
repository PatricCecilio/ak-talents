import { useEffect, useState } from 'react'
import { apiRequest } from '../services/api'
import { FEATURES_OFF, toPublicFeatures, type PublicFeatures } from '../services/featureFlags'

let cached: Promise<PublicFeatures> | null = null

function loadFeatures(): Promise<PublicFeatures> {
  cached ??= apiRequest<unknown>('/public/features', { auth: false })
    .then(toPublicFeatures)
    .catch(() => {
      cached = null // try again on the next page
      return FEATURES_OFF
    })
  return cached
}

/** Which optional features the API has on. `loaded` is false while asking (everything counts as off meanwhile). */
export function useFeatures(): PublicFeatures & { loaded: boolean } {
  const [state, setState] = useState<PublicFeatures & { loaded: boolean }>({ ...FEATURES_OFF, loaded: false })

  useEffect(() => {
    let active = true
    void loadFeatures().then((features) => {
      if (active) setState({ ...features, loaded: true })
    })
    return () => {
      active = false
    }
  }, [])

  return state
}
