import { screen } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { renderApp } from '../../test/render'
import { server } from '../../test/server'

describe('ApiStatus', () => {
  it('shows a loading state while the health check is pending', async () => {
    server.use(
      http.get('*/health', async () => {
        await delay('infinite')
        return HttpResponse.json({ status: 'ok', database: 'up' })
      }),
    )
    renderApp()

    expect(await screen.findByRole('status')).toHaveTextContent('Comprobando el servicio…')
  })

  it('shows the service as available when the API and database answer', async () => {
    renderApp()

    expect(await screen.findByText('Servicio disponible')).toBeInTheDocument()
  })

  it('shows a warning when the API answers 503 with the database down', async () => {
    server.use(
      http.get('*/health', () =>
        HttpResponse.json({ status: 'degraded', database: 'down' }, { status: 503 }),
      ),
    )
    renderApp()

    expect(
      await screen.findByText('Servicio con problemas en la base de datos'),
    ).toBeInTheDocument()
  })

  it('shows an error when the API cannot be reached', async () => {
    server.use(http.get('*/health', () => HttpResponse.error()))
    renderApp()

    expect(await screen.findByText('Servicio no disponible')).toBeInTheDocument()
  })
})
