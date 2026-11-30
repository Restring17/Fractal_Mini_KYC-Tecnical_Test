import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { afterAll, afterEach, beforeAll } from 'vitest'

import { server } from './server'

// jsdom does not implement object URLs (the document preview).
URL.createObjectURL = () => 'blob:preview'
URL.revokeObjectURL = () => undefined

// jsdom does not implement modal dialogs. This has no focus trap, Escape key or focus return.
HTMLDialogElement.prototype.showModal = function () {
  this.open = true
}
HTMLDialogElement.prototype.close = function () {
  this.open = false
  this.dispatchEvent(new Event('close'))
}

// jsdom has no layout, so it does not implement scrolling.
Element.prototype.scrollIntoView = () => undefined

beforeAll(() => {
  server.listen({ onUnhandledFrame: 'error' })
  // Node's `fetch` cannot send a jsdom `File` inside a form: it arrives empty and the request is
  // cut at some point. Without the body, the answers do not depend on that. `api.test.ts` checks
  // the form.
  const mswFetch = globalThis.fetch
  globalThis.fetch = (input, init) =>
    mswFetch(input, init?.body instanceof FormData ? { ...init, body: undefined } : init)
})
afterEach(() => {
  cleanup()
  server.resetHandlers()
})
afterAll(() => {
  server.close()
})
