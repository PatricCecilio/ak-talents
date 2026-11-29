import { useCallback, useEffect, useRef, useState } from 'react'

export type SaveState = 'idle' | 'saving' | 'saved'

// How long a button keeps showing "Salvo ✓" before going back to its normal label.
export const SAVED_MS = 2500

/** State of one save button: "saving" while the task runs, then "saved" for a moment; errors stay until the next try. */
export function useSaveState() {
  const [state, setState] = useState<SaveState>('idle')
  const [error, setError] = useState('')
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => () => window.clearTimeout(timer.current), [])

  const run = useCallback(async (task: () => Promise<unknown>, fallbackError: string): Promise<boolean> => {
    window.clearTimeout(timer.current)
    setError('')
    setState('saving')
    try {
      await task()
      setState('saved')
      timer.current = window.setTimeout(() => setState('idle'), SAVED_MS)
      return true
    } catch (err) {
      setState('idle')
      setError(err instanceof Error && err.message ? err.message : fallbackError)
      return false
    }
  }, [])

  const fail = useCallback((message: string) => {
    window.clearTimeout(timer.current)
    setState('idle')
    setError(message)
  }, [])

  return { state, error, run, fail, clearError: () => setError('') }
}
