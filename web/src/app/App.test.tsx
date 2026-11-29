import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { App } from './App'

describe('App', () => {
  it('renders the customer view with its providers', async () => {
    render(<App />)

    expect(await screen.findByRole('heading', { name: 'Verifica tu identidad' })).toBeInTheDocument()
    expect(await screen.findByText('Servicio disponible')).toBeInTheDocument()
  })
})
