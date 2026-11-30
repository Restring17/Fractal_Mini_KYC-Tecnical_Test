import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import { renderApp } from '../test/render'

describe('routes', () => {
  it('shows the customer view at /', async () => {
    renderApp('/')

    expect(await screen.findByRole('heading', { name: 'Verifica tu identidad' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Cliente' })).toHaveAttribute('aria-current', 'page')
  })

  it('shows the operator view at /operator', async () => {
    renderApp('/operator')

    expect(
      await screen.findByRole('heading', { name: 'Historial de verificaciones' }),
    ).toBeInTheDocument()
  })

  it('navigates between views with the main navigation', async () => {
    const user = userEvent.setup()
    renderApp('/')

    await user.click(await screen.findByRole('link', { name: 'Operador' }))

    expect(
      await screen.findByRole('heading', { name: 'Historial de verificaciones' }),
    ).toBeInTheDocument()
  })

  it('shows a not-found page for unknown paths', async () => {
    renderApp('/does-not-exist')

    expect(await screen.findByRole('heading', { name: 'Página no encontrada' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Volver al inicio' })).toHaveAttribute('href', '/')
  })

  it('offers a skip link to the main content', async () => {
    renderApp('/')

    expect(await screen.findByRole('link', { name: 'Saltar al contenido' })).toHaveAttribute(
      'href',
      '#main',
    )
  })

  it('shows the brand in the header and the API status in the footer', async () => {
    renderApp('/')

    const header = within(await screen.findByRole('banner'))
    expect(header.getByRole('img', { name: 'Fractal' })).toBeInTheDocument()
    expect(header.getByText('Onboarding Digital · KYC')).toBeInTheDocument()
    expect(header.queryByRole('status')).not.toBeInTheDocument()
    expect(within(screen.getByRole('contentinfo')).getByRole('status')).toBeInTheDocument()
  })
})
