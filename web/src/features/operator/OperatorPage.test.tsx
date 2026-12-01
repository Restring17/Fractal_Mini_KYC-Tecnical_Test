import { onlineManager } from '@tanstack/react-query'
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, HttpResponse } from 'msw'
import { afterEach, describe, expect, it } from 'vitest'

import {
  buildPage,
  buildSummaries,
  buildSummary,
  listHandler,
  problem,
} from '../../test/attempts'
import { renderApp } from '../../test/render'
import { server } from '../../test/server'

const searchInput = () => screen.getByRole('searchbox', { name: 'Buscar' })
const searchButton = () => screen.getByRole('button', { name: 'Buscar' })
const statusSelect = () => screen.getByRole('combobox', { name: 'Estado' })
const nextButton = () => screen.getByRole('button', { name: 'Página siguiente' })
const previousButton = () => screen.getByRole('button', { name: 'Página anterior' })
// jsdom does not apply the CSS, so both the table and the cards are visible in the tests.
const findTable = () => screen.findByRole('table', { name: 'Intentos' })
const table = () => screen.getByRole('table', { name: 'Intentos' })
const findCards = () => screen.findByRole('list', { name: 'Intentos' })

async function renderPage() {
  const user = userEvent.setup()
  const view = renderApp('/operator')
  await screen.findByRole('heading', { name: 'Historial de verificaciones' })
  return { user, ...view }
}

/** 46 attempts in three pages, as in the mockup. */
function respondWithPages() {
  const all = buildSummaries(46)
  const { handler, queries } = listHandler((query) => {
    const page = Number(query.get('page'))
    return HttpResponse.json(
      buildPage(all.slice((page - 1) * 20, page * 20), { page, total: all.length }),
    )
  })
  server.use(handler)
  return queries
}

describe('list', () => {
  it('shows the data of each attempt in the order of the API', async () => {
    server.use(
      listHandler(() =>
        HttpResponse.json(
          buildPage([
            buildSummary(),
            buildSummary({
              id: 'second',
              fullName: 'José Huamán Díaz',
              status: 'VERIFIED',
              flagCount: 0,
            }),
            buildSummary({ id: 'third', fullName: '', status: 'REJECTED', flagCount: 2 }),
          ]),
        ),
      ).handler,
    )
    await renderPage()

    const [, first, second, third] = within(await findTable()).getAllByRole('row')
    expect(
      within(table())
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Fecha y hora', 'Correo', 'Nombre', 'DNI', 'Puntaje', 'Estado', 'Marcas'])
    expect(first).toHaveTextContent('29/11/2026, 10:42')
    expect(first).toHaveTextContent('maria.fernandez@correo.com')
    expect(first).toHaveTextContent('María Fernández Torres')
    expect(first).toHaveTextContent('70154892')
    expect(first).toHaveTextContent('65')
    expect(first).toHaveTextContent('En revisión')
    expect(first).toHaveTextContent('1 marca')
    expect(second).toHaveTextContent('José Huamán Díaz')
    expect(second).toHaveTextContent('Verificado')
    expect(second).toHaveTextContent('Sin marcas')
    expect(third).toHaveTextContent('No se pudo leer')
    expect(third).toHaveTextContent('Rechazado')
    expect(third).toHaveTextContent('2 marcas')
  })

  it('shows the same data in the cards', async () => {
    server.use(listHandler(() => HttpResponse.json(buildPage([buildSummary()]))).handler)
    await renderPage()

    const [card] = within(await findCards()).getAllByRole('listitem')
    for (const text of [
      '29/11/2026, 10:42',
      'maria.fernandez@correo.com',
      'María Fernández Torres',
      'DNI 70154892',
      '65/100',
      'En revisión',
      '1 marca',
    ]) {
      expect(card).toHaveTextContent(text)
    }
  })

  it('shows that it is loading', async () => {
    server.use(
      listHandler(async () => {
        await delay('infinite')
        return HttpResponse.json(buildPage([]))
      }).handler,
    )
    await renderPage()

    expect(screen.getByText('Cargando intentos…')).toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText(/Página/)).not.toBeInTheDocument()
  })

  it('shows a message when there are no attempts', async () => {
    const { handler, queries } = listHandler(() => HttpResponse.json(buildPage([])))
    server.use(handler)
    await renderPage()

    expect(await screen.findByText('Aún no hay intentos')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Quitar filtros' })).not.toBeInTheDocument()
    expect(screen.queryByRole('table')).not.toBeInTheDocument()
    expect(screen.queryByText(/Página/)).not.toBeInTheDocument()
    expect(queries).toEqual([{ page: '1' }])
  })

  it('retries a server error once, and again when asked', async () => {
    let isDown = true
    const { handler, queries } = listHandler(() =>
      isDown ? problem(500, 'internal_error') : HttpResponse.json(buildPage([buildSummary()])),
    )
    server.use(handler)
    const { user } = await renderPage()

    expect(await screen.findByRole('alert')).toHaveTextContent(/problema en el servicio/)
    expect(queries).toHaveLength(2)

    isDown = false
    await user.click(screen.getByRole('button', { name: 'Reintentar' }))

    expect(await findTable()).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Resultados' })).toHaveFocus()
  })

  it('keeps the focus in the results when trying again also fails', async () => {
    const { handler, queries } = listHandler(() => problem(500, 'internal_error'))
    server.use(handler)
    const { user } = await renderPage()
    ;(await screen.findByRole('button', { name: 'Reintentar' })).focus()

    await user.keyboard('{Enter}')
    await waitFor(() => {
      expect(queries).toHaveLength(4)
    })

    expect(await screen.findByRole('button', { name: 'Reintentar' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Resultados' })).toHaveFocus()
  })

  it('asks again when the view is opened again', async () => {
    const { handler, queries } = listHandler(() => HttpResponse.json(buildPage([])))
    server.use(handler)
    const { user, queryClient } = await renderPage()
    await screen.findByText('Aún no hay intentos')

    await user.click(screen.getByRole('link', { name: 'Cliente' }))

    // The list has personal data, so it does not stay in the cache.
    await waitFor(() => {
      expect(queryClient.getQueryCache().findAll({ queryKey: ['attempts'] })).toEqual([])
    })
    await user.click(screen.getByRole('link', { name: 'Operador' }))
    await waitFor(() => {
      expect(queries).toHaveLength(2)
    })
  })

  describe('without connection', () => {
    afterEach(() => {
      onlineManager.setOnline(true)
    })

    it('shows the error instead of waiting', async () => {
      onlineManager.setOnline(false)
      server.use(listHandler(() => HttpResponse.error()).handler)
      await renderPage()

      expect(await screen.findByRole('alert')).toHaveTextContent(/Revisa tu conexión/)
    })
  })
})

describe('filters', () => {
  it('filters by status when it is chosen, without sending the typed search', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()
    await findTable()
    expect(
      within(statusSelect())
        .getAllByRole('option')
        .map((option) => option.textContent),
    ).toEqual(['Todos', 'Verificado', 'En revisión', 'Rechazado'])

    await user.type(searchInput(), '7015')
    await user.selectOptions(statusSelect(), 'Rechazado')
    await waitFor(() => {
      expect(queries.at(-1)).toEqual({ page: '1', status: 'REJECTED' })
    })

    await user.selectOptions(statusSelect(), 'Todos')
    await waitFor(() => {
      expect(queries.at(-1)).toEqual({ page: '1' })
    })
  })

  it('searches with Enter and with the button, and an empty search removes it', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()
    await findTable()

    await user.type(searchInput(), ' 70154892 {Enter}')
    await waitFor(() => {
      expect(queries.at(-1)).toEqual({ page: '1', q: '70154892' })
    })

    await user.clear(searchInput())
    await user.type(searchInput(), 'ana+kyc@correo.com')
    await user.click(searchButton())
    await waitFor(() => {
      expect(queries.at(-1)).toEqual({ page: '1', q: 'ana+kyc@correo.com' })
    })

    await user.clear(searchInput())
    await user.click(searchButton())
    await waitFor(() => {
      expect(queries.at(-1)).toEqual({ page: '1' })
    })
  })

  it('combines both filters', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()

    await user.selectOptions(statusSelect(), 'Verificado')
    await user.type(searchInput(), '70154892{Enter}')

    await waitFor(() => {
      expect(queries.at(-1)).toEqual({ page: '1', status: 'VERIFIED', q: '70154892' })
    })
  })

  it('asks again when the same search is sent', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()
    await findTable()

    await user.click(searchButton())

    await waitFor(() => {
      expect(queries).toEqual([{ page: '1' }, { page: '1' }])
    })
  })

  it('goes back to page 1 when the same search is sent from another page', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()
    await findTable()
    await user.click(nextButton())
    await screen.findByText('21–40 de 46 intentos')

    await user.click(searchButton())

    expect(await screen.findByText('1–20 de 46 intentos')).toBeInTheDocument()
    expect(queries.map(({ page }) => page)).toEqual(['1', '2', '1'])
  })

  it('does not send a search that is not valid', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()
    await findTable()

    await user.type(searchInput(), '7015')
    await user.click(searchButton())

    expect(searchInput()).toBeInvalid()
    expect(searchInput()).toHaveAccessibleDescription(
      'Ingresa un DNI de 8 dígitos o un correo completo.',
    )
    expect(searchInput()).toHaveFocus()
    expect(queries).toHaveLength(1)

    await user.type(searchInput(), '4892')
    expect(searchInput()).toBeValid()
  })

  it('shows next to the search that the API rejected it, without retrying', async () => {
    const { handler, queries } = listHandler((query) =>
      query.has('q')
        ? problem(422, 'validation_error', ['q'])
        : HttpResponse.json(buildPage([buildSummary()])),
    )
    server.use(handler)
    const { user } = await renderPage()
    await findTable()

    await user.type(searchInput(), 'ana@correo.con{Enter}')

    expect(await screen.findByRole('alert')).toHaveTextContent(/consulta no es válida/)
    expect(searchInput()).toBeInvalid()
    expect(queries).toHaveLength(2)
  })

  it('offers to remove the filters when nothing matches', async () => {
    const { handler } = listHandler((query) =>
      HttpResponse.json(buildPage(query.has('q') ? [] : [buildSummary()])),
    )
    server.use(handler)
    const { user } = await renderPage()
    await user.selectOptions(statusSelect(), 'Verificado')
    await user.type(searchInput(), '70154892{Enter}')

    expect(await screen.findByText('Ningún intento coincide')).toBeInTheDocument()
    expect(screen.queryByText('Aún no hay intentos')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Quitar filtros' }))

    expect(await findTable()).toBeInTheDocument()
    expect(searchInput()).toHaveValue('')
    expect(searchInput()).toHaveFocus()
    expect(statusSelect()).toHaveDisplayValue('Todos')
  })

  it.each<[string, (user: ReturnType<typeof userEvent.setup>) => Promise<void>]>([
    ['the status', (user) => user.selectOptions(statusSelect(), 'Rechazado')],
    ['the search', (user) => user.type(searchInput(), '70154892{Enter}')],
  ])('also offers it with only %s', async (_, filter) => {
    const { user } = await renderPage()

    await filter(user)

    expect(await screen.findByText('Ningún intento coincide')).toBeInTheDocument()
  })
})

describe('pagination', () => {
  it('moves between the pages', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()

    expect(await screen.findByText('1–20 de 46 intentos')).toBeInTheDocument()
    expect(screen.getByText('Página 1 de 3')).toBeInTheDocument()
    expect(previousButton()).toHaveAttribute('aria-disabled', 'true')

    await user.click(nextButton())
    expect(await screen.findByText('21–40 de 46 intentos')).toBeInTheDocument()
    expect(within(table()).getByText('Cliente 21')).toBeInTheDocument()

    await user.click(nextButton())
    expect(await screen.findByText('41–46 de 46 intentos')).toBeInTheDocument()
    expect(screen.getByText('Página 3 de 3')).toBeInTheDocument()
    expect(nextButton()).toHaveAttribute('aria-disabled', 'true')

    await user.click(previousButton())
    expect(await screen.findByText('21–40 de 46 intentos')).toBeInTheDocument()
    expect(queries.map(({ page }) => page)).toEqual(['1', '2', '3', '2'])
  })

  it('keeps the focus on the button at both ends, where it does nothing', async () => {
    const queries = respondWithPages()
    const { user } = await renderPage()
    await findTable()

    nextButton().focus()
    await user.keyboard('{Enter}')
    await screen.findByText('21–40 de 46 intentos')
    await user.keyboard('{Enter}')
    await screen.findByText('41–46 de 46 intentos')
    expect(nextButton()).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(nextButton()).toHaveFocus()
    expect(screen.getByText('Página 3 de 3')).toBeInTheDocument()

    previousButton().focus()
    await user.keyboard('{Enter}')
    await screen.findByText('21–40 de 46 intentos')
    await user.keyboard('{Enter}')
    await screen.findByText('1–20 de 46 intentos')
    expect(previousButton()).toHaveFocus()
    await user.keyboard('{Enter}')
    await delay(50)

    expect(previousButton()).toHaveFocus()
    expect(screen.getByText('Página 1 de 3')).toBeInTheDocument()
    expect(queries.map(({ page }) => page)).toEqual(['1', '2', '3', '2', '1'])
  })

  it('has one page for exactly 20 attempts', async () => {
    server.use(listHandler(() => HttpResponse.json(buildPage(buildSummaries(20)))).handler)
    await renderPage()

    expect(await screen.findByText('Página 1 de 1')).toBeInTheDocument()
    expect(nextButton()).toHaveAttribute('aria-disabled', 'true')
  })

  it('counts one attempt in the singular', async () => {
    server.use(listHandler(() => HttpResponse.json(buildPage([buildSummary()]))).handler)
    await renderPage()

    expect(await screen.findByText('1–1 de 1 intento')).toBeInTheDocument()
  })

  it('keeps the rows while another page loads', async () => {
    const all = buildSummaries(40)
    server.use(
      listHandler(async (query) => {
        if (query.get('page') === '2') await delay('infinite')
        return HttpResponse.json(buildPage(all.slice(0, 20), { total: 40 }))
      }).handler,
    )
    const { user } = await renderPage()
    await findTable()

    await user.click(nextButton())

    expect(within(table()).getByText('Cliente 1')).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Resultados' })).toHaveAttribute('aria-busy', 'true')
    expect(screen.getByText('Página 2 de 2')).toBeInTheDocument()
  })

  it.each<[string, (user: ReturnType<typeof userEvent.setup>) => Promise<void>]>([
    ['the status', (user) => user.selectOptions(statusSelect(), 'Verificado')],
    ['the search', (user) => user.type(searchInput(), '70154892{Enter}')],
  ])('goes back to page 1 without the old rows when %s changes', async (_, change) => {
    const all = buildSummaries(40)
    const { handler, queries } = listHandler(async (query) => {
      if (query.has('status') || query.has('q')) await delay('infinite')
      const page = Number(query.get('page'))
      return HttpResponse.json(
        buildPage(all.slice((page - 1) * 20, page * 20), { page, total: 40 }),
      )
    })
    server.use(handler)
    const { user } = await renderPage()
    await findTable()
    await user.click(nextButton())
    await screen.findByText('21–40 de 40 intentos')

    await change(user)

    expect(await screen.findByText('Cargando intentos…')).toBeInTheDocument()
    expect(screen.queryByText('Cliente 21')).not.toBeInTheDocument()
    expect(queries.at(-1)).toMatchObject({ page: '1' })
  })
})
