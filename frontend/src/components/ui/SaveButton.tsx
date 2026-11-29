import type { ButtonHTMLAttributes, ReactNode } from 'react'
import type { SaveState } from '../../hooks/useSaveState'

interface SaveButtonProps extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, 'children'> {
  state: SaveState
  /** Normal label ("Salvar perfil"). */
  label: ReactNode
  savingLabel?: string
  savedLabel?: string
  /** Shown right under the button (role="alert"), not at the top of the page. */
  error?: string
  variant?: 'primary' | 'secondary'
  /** Extra content next to the button (e.g. a hint), on the same line from sm: up. */
  aside?: ReactNode
  wrapperClassName?: string
}

const tones = {
  primary: 'bg-brand-700 text-white shadow-lg shadow-slate-900/10 hover:bg-brand-600',
  secondary: 'border border-slate-300 bg-white text-ink-800 hover:border-gold-500 hover:text-ink-950',
}

// The button tells how the save went: "Salvando…" while it runs, then "Salvo ✓" for a moment. A problem is shown right
// under it, so the person does not have to look for a message at the top of the page.
export function SaveButton({
  state,
  label,
  savingLabel = 'Salvando…',
  savedLabel = 'Salvo ✓',
  error,
  variant = 'primary',
  aside,
  wrapperClassName = '',
  className = '',
  disabled,
  ...props
}: SaveButtonProps) {
  const saved = state === 'saved'
  return (
    <div className={`grid gap-2 ${wrapperClassName}`}>
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center">
        <button
          {...props}
          disabled={disabled || state === 'saving'}
          aria-busy={state === 'saving' || undefined}
          className={`inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-5 text-sm font-black transition disabled:cursor-not-allowed disabled:opacity-80 ${
            saved ? 'bg-emerald-600 text-white hover:bg-emerald-600' : tones[variant]
          } ${className}`}
        >
          {state === 'saving' ? <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" aria-hidden="true" /> : null}
          {state === 'saving' ? savingLabel : saved ? savedLabel : label}
        </button>
        {aside}
      </div>
      {/* Read out by screen readers when the save ends. */}
      <span role="status" className="sr-only">
        {saved ? savedLabel : ''}
      </span>
      {error ? (
        <p role="alert" className="text-sm font-semibold text-red-700">
          {error}
        </p>
      ) : null}
    </div>
  )
}
