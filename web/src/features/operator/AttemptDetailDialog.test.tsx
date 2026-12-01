import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it } from 'vitest'

import type { AttemptDetail } from '../../shared/verification/schema'
import {
  ATTEMPT_URL,
  buildDetail,
  buildPage,
  buildSummary,
  listHandler,
  problem,
} from '../../test/attempts'
import { renderApp } from '../../test/render'
import { server } from '../../test/server'

const summary = buildSummary()
const other = buildSummary({
  id: 'b7f1c9a2-0000-4000-8000-000000000001',
  createdAt: '2026-11-28T14:30:00Z',
  email: 'm.fernandez@correo.com',
  score: 100,
  status: 'VERIFIED',
  flagCount: 0,
})

const dialog = () => screen.getByRole('dialog', { name: 'Detalle del intento' })
const title = () => within(dialog()).getByRole('heading', { name: 'Detalle del intento' })

/** Answers with the attempt of each ID. Without one, it never answers. */
function respondWithDetails(...details: AttemptDetail[]) {
  const ids: unknown[] = []
  server.use(
    http.get(ATTEMPT_URL, async ({ params }) => {
      ids.push(params.id)
      const detail = details.find(({ id }) => id === params.id)
      if (!detail) await delay('infinite')
      return HttpResponse.json(detail)
    }),
  )
  return ids
}

async function openDetail() {
  const user = userEvent.setup()
  const view = renderApp('/operator')
  const table = await screen.findByRole('table', { name: 'Intentos' })
  await user.click(within(table).getByRole('button', { name: /Ver el intento/ }))
  return { user, ...view }
}

beforeEach(() => {
  server.use(listHandler(() => HttpResponse.json(buildPage([summary]))).handler)
})

describe('attempt button', () => {
  it('names the attempt by its date and DNI', async () => {
    renderApp('/operator')
    const table = await screen.findByRole('table', { name: 'Intentos' })

    expect(
      within(table).getByRole('button', {
        name: 'Ver el intento del 29/11/2026, 10:42, DNI 70154892',
      }),
    ).toBeInTheDocument()
  })

  it('opens the detail from a card', async () => {
    const ids = respondWithDetails(buildDetail())
    const user = userEvent.setup()
    renderApp('/operator')
    const cards = await screen.findByRole('list', { name: 'Intentos' })

    await user.click(within(cards).getByRole('button', { name: /Ver el intento/ }))

    expect(await within(dialog()).findByText('Motivo')).toBeInTheDocument()
    expect(ids).toEqual([summary.id])
  })
})

describe('detail', () => {
  it('shows the status, reason, flags, data and checks', async () => {
    const checks = buildDetail().checks.map((check) =>
      check.type === 'CHECK_DIGIT' ? { ...check, passed: false, points: 0 } : check,
    )
    const ids = respondWithDetails(buildDetail({ checks }))
    await openDetail()

    expect(await within(dialog()).findByText('Motivo')).toBeInTheDocument()
    expect(within(dialog()).getByText('En revisión')).toBeInTheDocument()
    expect(within(dialog()).getByText('El intento tiene al menos una marca.')).toBeInTheDocument()
    expect(within(dialog()).getByText('Dígito verificador inconsistente')).toBeInTheDocument()
    const values = within(dialog())
      .getAllByRole('definition')
      .map((value) => value.textContent)
    expect(values).toEqual([
      'María Fernández Torres',
      '70154892',
      '8',
      '14/05/1994',
      '20/08/2031',
      'maria.fernandez@correo.com',
      '29/11/2026, 10:42',
    ])
    expect(within(dialog()).getByText('65')).toBeInTheDocument()
    const shownChecks = within(within(dialog()).getByRole('list', { name: 'Comprobaciones' }))
    expect(shownChecks.getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      'Dígito verificadorNo cumple0/35',
      'Formato del nombreCumple30/30',
      'Rostro en la imagenCumple20/20',
      'Nitidez de la imagenCumple15/15',
    ])
    expect(within(dialog()).getByText('No hay otros intentos.')).toBeInTheDocument()
    expect(ids).toEqual([summary.id])
  })

  it('says which data could not be read', async () => {
    respondWithDetails(
      buildDetail({
        document: {
          fullName: '',
          dni: '70154892',
          checkDigit: null,
          birthDate: null,
          expiryDate: null,
        },
      }),
    )
    await openDetail()

    expect(await within(dialog()).findAllByText('No se pudo leer')).toHaveLength(4)
  })

  it('shows that it is loading, with the focus on the title', async () => {
    respondWithDetails()
    await openDetail()

    expect(within(dialog()).getByText('Cargando el intento…')).toBeInTheDocument()
    expect(title()).toHaveFocus()
  })

  it('opens another attempt of the customer without showing the previous data', async () => {
    const ids = respondWithDetails(buildDetail({ otherAttempts: [other] }))
    const { user } = await openDetail()
    const others = await within(dialog()).findByRole('list', {
      name: 'Otros intentos del cliente',
    })
    expect(others).toHaveTextContent('28/11/2026, 09:30')
    expect(others).toHaveTextContent('m.fernandez@correo.com')
    expect(others).toHaveTextContent('100/100')
    expect(others).toHaveTextContent('Verificado')

    await user.click(within(others).getByRole('button'))

    expect(within(dialog()).getByText('Cargando el intento…')).toBeInTheDocument()
    expect(within(dialog()).queryByText('Motivo')).not.toBeInTheDocument()
    expect(within(dialog()).queryByText('En revisión')).not.toBeInTheDocument()
    expect(title()).toHaveFocus()
    await waitFor(() => {
      expect(ids).toEqual([summary.id, other.id])
    })
  })

  it('shows the data of the other attempt', async () => {
    respondWithDetails(
      buildDetail({ otherAttempts: [other] }),
      buildDetail({ id: other.id, status: 'VERIFIED', flags: [], otherAttempts: [summary] }),
    )
    const { user } = await openDetail()
    const others = await within(dialog()).findByRole('list', {
      name: 'Otros intentos del cliente',
    })

    await user.click(within(others).getByRole('button'))

    expect(await within(dialog()).findByText('Sin marcas')).toBeInTheDocument()
  })

  it('says that the attempt does not exist, without retrying', async () => {
    let requests = 0
    server.use(
      http.get(ATTEMPT_URL, () => {
        requests += 1
        return problem(404, 'not_found')
      }),
    )
    await openDetail()

    expect(await within(dialog()).findByRole('alert')).toHaveTextContent(/El intento no existe/)
    expect(requests).toBe(1)
  })

  it('tries again when asked', async () => {
    let isDown = true
    server.use(
      http.get(ATTEMPT_URL, () =>
        isDown ? problem(500, 'internal_error') : HttpResponse.json(buildDetail()),
      ),
    )
    const { user } = await openDetail()
    await within(dialog()).findByRole('alert')

    isDown = false
    await user.click(within(dialog()).getByRole('button', { name: 'Reintentar' }))

    expect(await within(dialog()).findByText('Motivo')).toBeInTheDocument()
    expect(within(dialog()).getByRole('heading', { name: 'Detalle del intento' })).toHaveFocus()
  })

  it('closes with the button, and nothing stays in the cache', async () => {
    const ids = respondWithDetails(buildDetail())
    const { user, queryClient } = await openDetail()
    await within(dialog()).findByText('Motivo')

    await user.click(within(dialog()).getByRole('button', { name: 'Cerrar' }))

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await waitFor(() => {
      expect(queryClient.getQueryCache().findAll({ queryKey: ['attempt'] })).toEqual([])
    })

    const table = screen.getByRole('table', { name: 'Intentos' })
    await user.click(within(table).getByRole('button', { name: /Ver el intento/ }))
    expect(await within(dialog()).findByText('Motivo')).toBeInTheDocument()
    expect(ids).toEqual([summary.id, summary.id])
  })
})
