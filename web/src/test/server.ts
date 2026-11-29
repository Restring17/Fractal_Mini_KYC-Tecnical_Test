import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

/** Default handlers: a healthy API. Tests override them with `server.use(...)`. */
export const handlers = [
  http.get('*/health', () => HttpResponse.json({ status: 'ok', database: 'up' })),
]

export const server = setupServer(...handlers)
