import { useCallback, useEffect, useRef, useState } from 'react'
import { type ApiError, toApiError } from '../api/client'

/**
 * Load data on mount and whenever `deps` change; `reload` refetches.
 * Responses for outdated deps are ignored, so quick changes cannot show stale data.
 */
export function useAsync<T>(loader: () => Promise<T>, deps: readonly unknown[] = []) {
  const [data, setData] = useState<T | null>(null)
  const [error, setError] = useState<ApiError | null>(null)
  const [loading, setLoading] = useState(true)
  const loaderRef = useRef(loader)
  const requestId = useRef(0)

  useEffect(() => {
    loaderRef.current = loader
  })

  const fetchData = useCallback(async () => {
    const id = ++requestId.current
    try {
      const result = await loaderRef.current()
      if (id !== requestId.current) return
      setData(result)
      setError(null)
    } catch (e) {
      if (id !== requestId.current) return
      setError(toApiError(e))
    } finally {
      if (id === requestId.current) setLoading(false)
    }
  }, [])

  const reload = useCallback(async () => {
    setLoading(true)
    await fetchData()
  }, [fetchData])

  useEffect(() => {
    void fetchData()
    return () => {
      // Intentionally reads the live counter: invalidates whatever request is in flight.
      // eslint-disable-next-line react-hooks/exhaustive-deps
      requestId.current++
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fetchData, ...deps])

  return { data, error, loading, reload, setData }
}

/** Run a mutation and keep its pending/error state for a form or modal. */
export function useAction() {
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const run = useCallback(async <R,>(fn: () => Promise<R>): Promise<R | undefined> => {
    setPending(true)
    setError(null)
    try {
      return await fn()
    } catch (e) {
      setError(toApiError(e))
      return undefined
    } finally {
      setPending(false)
    }
  }, [])

  return { pending, error, setError, run }
}
