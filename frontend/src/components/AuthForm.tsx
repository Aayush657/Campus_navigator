import { useState, type FormEvent } from 'react'
import type { Session } from '../api/session'
import { TEXT } from '../text'
import { primaryBtn } from './ui'

const input = 'mt-1 h-10 w-full rounded-md border border-gray-300 bg-white px-2.5 font-normal dark:border-gray-700 dark:bg-gray-800'

export function AuthForm({ session }: { session: Session }) {
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      if (mode === 'login') await session.login(email, password)
      else await session.register(email, password, name)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Something went wrong.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <h2 className="text-lg font-bold">{mode === 'login' ? TEXT.signIn : TEXT.signUp}</h2>
      {mode === 'register' && (
        <label className="text-sm font-medium">
          {TEXT.displayName}
          <input className={input} value={name} onChange={(e) => setName(e.target.value)} required maxLength={80} autoComplete="name" />
        </label>
      )}
      <label className="text-sm font-medium">
        {TEXT.email}
        <input className={input} type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="email" />
      </label>
      <label className="text-sm font-medium">
        {TEXT.password}
        <input
          className={input}
          type="password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
          minLength={mode === 'register' ? 8 : 1}
          maxLength={128}
          autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
        />
        {mode === 'register' && <span className="mt-1 block text-xs font-normal text-gray-500">{TEXT.passwordHint}</span>}
      </label>
      {error && (
        <p role="alert" className="rounded-md bg-red-50 p-2 text-sm text-red-800 dark:bg-red-950 dark:text-red-200">
          {error}
        </p>
      )}
      <button type="submit" className={primaryBtn} disabled={busy}>
        {busy ? '...' : mode === 'login' ? TEXT.signIn : TEXT.signUp}
      </button>
      <p className="text-sm text-gray-600 dark:text-gray-400">
        {mode === 'login' ? TEXT.noAccount : TEXT.haveAccount}{' '}
        <button type="button" className="text-blue-700 underline dark:text-blue-400" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
          {mode === 'login' ? TEXT.signUp : TEXT.signIn}
        </button>
      </p>
    </form>
  )
}
