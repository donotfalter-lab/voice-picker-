import { useCallback, useEffect, useLayoutEffect, useReducer, useRef } from 'react'

/**
 * useReducer plus two things the voice loop needs, because it lives outside
 * React's render cycle:
 *   stateRef      - the state from the latest render, readable from async code
 *   whenSettled() - resolves once every dispatched action has been rendered
 *                   and no API call is in flight (state.busy is false)
 * Counting dispatches vs. rendered dispatches is how we know React has caught
 * up. (Every reducer case returns a new object, so every dispatch renders.)
 */
export function useTrackedReducer(reducer, initialState) {
  const [state, rawDispatch] = useReducer(reducer, initialState)
  const stateRef = useRef(state)
  const sent = useRef(0)
  const rendered = useRef(0)
  const waiters = useRef([])

  const dispatch = useCallback((action) => {
    sent.current += 1
    rawDispatch(action)
  }, [])

  useLayoutEffect(() => {
    stateRef.current = state
    rendered.current = sent.current
  })

  // Only wakes up waiters; never starts listening or speaking itself.
  useEffect(() => {
    waiters.current = waiters.current.filter((check) => !check())
  })

  const whenSettled = useCallback(
    () =>
      new Promise((resolve) => {
        const check = () => {
          if (rendered.current !== sent.current || stateRef.current.busy) return false
          resolve()
          return true
        }
        if (!check()) waiters.current.push(check)
      }),
    [],
  )

  return [state, dispatch, stateRef, whenSettled]
}
