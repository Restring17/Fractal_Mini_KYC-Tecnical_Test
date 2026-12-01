import { http, HttpResponse } from 'msw'
import { setupServer } from 'msw/node'

import { buildPage } from './attempts'
import { VERIFICATIONS_URL } from './verification'

/** Default handlers: a healthy API without attempts. Tests override them with `server.use(...)`. */
export const handlers = [
  http.get('*/health', () => HttpResponse.json({ status: 'ok', database: 'up' })),
  http.get(VERIFICATIONS_URL, () => HttpResponse.json(buildPage([]))),
]

export const server = setupServer(...handlers)
