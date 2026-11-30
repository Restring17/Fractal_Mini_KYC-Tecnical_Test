import { onlineManager } from '@tanstack/react-query'
import { createEvent, fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { answerWith, buildAnswer, QUESTIONS_URL } from '../../test/faq'
import { renderApp } from '../../test/render'
import { server } from '../../test/server'

const QUESTION = '¿Qué foto subo?'

const launcher = () => screen.findByRole('button', { name: 'Asistente' })
const panel = () => screen.getByRole('dialog', { name: 'Asistente' })
const field = () => screen.getByRole('textbox', { name: 'Tu pregunta' })
const sendButton = () => screen.getByRole('button', { name: 'Enviar' })
const closeButton = () => screen.getByRole('button', { name: 'Cerrar' })
const turns = () => within(screen.getByRole('log')).queryAllByRole('article')

async function openAssistant() {
  const user = userEvent.setup()
  const view = renderApp()
  await user.click(await launcher())
  return { user, ...view }
}

async function ask(question = QUESTION) {
  const context = await openAssistant()
  await context.user.type(field(), question)
  await context.user.click(sendButton())
  return context
}

/** Keeps the question waiting until `release` is called. */
function holdAnswer() {
  const requests: string[] = []
  let release: () => void = () => undefined
  const released = new Promise<void>((resolve) => {
    release = resolve
  })
  server.use(
    http.post(QUESTIONS_URL, async ({ request }) => {
      requests.push(request.url)
      await released
      return HttpResponse.json(buildAnswer())
    }),
  )
  return { requests, release }
}

function failWith(status: number, code: string, headers?: Record<string, string>) {
  return http.post(QUESTIONS_URL, () => HttpResponse.json({ code }, { status, headers }))
}

describe('panel', () => {
  it('is closed until the customer opens it, and focuses its title', async () => {
    const user = userEvent.setup()
    renderApp()
    const button = await launcher()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()

    await user.click(button)

    expect(panel()).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Asistente' })).toHaveFocus()
  })

  it('explains that each question is answered on its own', async () => {
    await openAssistant()

    expect(panel()).toHaveTextContent('Cada pregunta se responde por separado')
  })

  it('warns next to the field about personal data', async () => {
    await openAssistant()

    expect(field()).toHaveAccessibleDescription(
      /No escribas datos personales, como tu número de DNI: tus preguntas se procesan con Gemini, un servicio externo de Google\./,
    )
  })

  it.each(['/operator', '/does-not-exist'])('is not offered at %s', async (path) => {
    renderApp(path)
    await screen.findByRole('heading', { level: 1 })

    expect(screen.queryByRole('button', { name: 'Asistente' })).not.toBeInTheDocument()
  })

  it('keeps the form of the customer', async () => {
    const user = userEvent.setup()
    renderApp()
    await user.type(await screen.findByLabelText('Correo electrónico'), 'ana@correo.com')

    await user.click(await launcher())
    await user.click(closeButton())

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    expect(screen.getByLabelText('Correo electrónico')).toHaveValue('ana@correo.com')
  })
})

describe('answer', () => {
  it('shows the question, the answer and its sources, and empties the field', async () => {
    const { handler, bodies } = answerWith(buildAnswer())
    server.use(handler)
    await ask(`  ${QUESTION} `)

    const sources = await screen.findByRole('list', { name: 'Fuentes' })
    expect(within(sources).getAllByRole('listitem').map((item) => item.textContent)).toEqual([
      '¿Qué formatos de imagen se aceptan?',
      '¿Cuánto puede pesar la foto?',
    ])
    expect(turns()).toHaveLength(1)
    expect(turns()[0]).toHaveTextContent(QUESTION)
    expect(turns()[0]).toHaveTextContent('La foto debe ser JPG o PNG')
    expect(field()).toHaveValue('')
    expect(bodies).toEqual([{ question: QUESTION }])
  })

  it('shows no sources when the assistant does not have the information', async () => {
    const answer = 'No tengo esa información. Para resolver tu duda, contacta con el banco.'
    server.use(answerWith(buildAnswer({ answered: false, answer, sources: [] })).handler)
    await ask()

    expect(await screen.findByText(answer)).toBeInTheDocument()
    expect(screen.queryByText('Fuentes')).not.toBeInTheDocument()
  })

  it('shows the text as it is, without HTML or Markdown', async () => {
    const answer = '<b>Usa</b> **JPG**'
    server.use(answerWith(buildAnswer({ answer })).handler)
    await ask()

    expect(await screen.findByText(answer)).toBeInTheDocument()
  })

  it('keeps every turn in order, even when a question is repeated', async () => {
    const consoleError = vi.spyOn(console, 'error')
    server.use(
      answerWith(buildAnswer({ answer: 'Primera.' }), buildAnswer({ answer: 'Segunda.' })).handler,
    )
    const { user } = await ask()
    await screen.findByText('Primera.')

    await user.type(field(), QUESTION)
    await user.click(sendButton())

    await screen.findByText('Segunda.')
    expect(turns()).toHaveLength(2)
    expect(turns()[0]).toHaveTextContent('Primera.')
    expect(turns()[1]).toHaveTextContent('Segunda.')
    // React reports repeated keys here.
    expect(consoleError).not.toHaveBeenCalled()
  })

  it('scrolls to the last turn when it arrives and when the panel opens again', async () => {
    const scroll = vi.spyOn(Element.prototype, 'scrollIntoView')
    server.use(answerWith(buildAnswer()).handler)
    const { user } = await ask()
    await screen.findByText(buildAnswer().answer)
    expect(scroll.mock.contexts).toEqual([turns()[0]])

    await user.type(field(), 'Otra duda{Enter}')
    await waitFor(() => {
      expect(turns()).toHaveLength(2)
    })
    expect(scroll.mock.contexts).toEqual([turns()[0], turns()[1]])

    // A closed dialog is not rendered, so the browser forgets its scroll position.
    await user.click(closeButton())
    await user.click(await launcher())

    expect(scroll.mock.contexts).toEqual([turns()[0], turns()[1], turns()[1]])
  })
})

describe('while waiting', () => {
  it('shows the progress, keeps the text and blocks the field', async () => {
    const { release } = holdAnswer()
    await ask()

    expect(await within(panel()).findByText('Buscando una respuesta…')).toHaveAttribute(
      'role',
      'status',
    )
    expect(field()).toHaveValue(QUESTION)
    expect(field()).toHaveAttribute('readonly')
    // Still focusable: disabling the focused button would lose the focus.
    expect(sendButton()).toHaveAttribute('aria-disabled', 'true')
    expect(sendButton()).toHaveFocus()

    release()
    await screen.findByText(buildAnswer().answer)
    expect(screen.queryByText('Buscando una respuesta…')).not.toBeInTheDocument()
    expect(field()).not.toHaveAttribute('readonly')
    expect(sendButton()).toHaveAttribute('aria-disabled', 'false')
  })

  it('sends one question when the button is pressed several times', async () => {
    const { requests, release } = holdAnswer()
    const { user } = await openAssistant()
    await user.type(field(), QUESTION)

    // Both before the next render.
    fireEvent.click(sendButton())
    fireEvent.click(sendButton())
    await screen.findByText('Buscando una respuesta…')
    await user.click(sendButton())
    await user.type(field(), '{Enter}')

    release()
    await screen.findByText(buildAnswer().answer)
    expect(requests).toHaveLength(1)
    expect(turns()).toHaveLength(1)
  })

  it('receives the answer with the panel closed', async () => {
    const { release } = holdAnswer()
    const { user } = await ask()
    await screen.findByText('Buscando una respuesta…')
    await user.click(closeButton())

    release()
    await waitFor(() => {
      expect(screen.queryByText('Buscando una respuesta…')).not.toBeInTheDocument()
    })
    await user.click(await launcher())

    expect(turns()).toHaveLength(1)
    expect(field()).toHaveValue('')
  })
})

describe('errors', () => {
  it('keeps the question and sends it again only when asked', async () => {
    let failures = 0
    server.use(
      http.post(QUESTIONS_URL, () => {
        failures += 1
        return HttpResponse.json(
          { code: 'ai_unavailable' },
          { status: 503, headers: { 'Retry-After': '30' } },
        )
      }),
    )
    const { user } = await ask()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('El asistente no está disponible')
    expect(alert).toHaveTextContent('Vuelve a intentarlo en 30 segundos.')
    expect(field()).toHaveValue(QUESTION)
    expect(turns()).toHaveLength(0)
    await delay(50)
    expect(failures).toBe(1)

    server.use(answerWith(buildAnswer()).handler)
    await user.click(sendButton())

    await screen.findByText(buildAnswer().answer)
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('shows the message of each error', async () => {
    server.use(failWith(429, 'rate_limited', { 'Retry-After': '5' }))
    await ask()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Hiciste demasiadas preguntas seguidas',
    )
  })
})

describe('offline', () => {
  afterEach(() => {
    onlineManager.setOnline(true)
  })

  it('shows an error instead of sending the question later', async () => {
    server.use(http.post(QUESTIONS_URL, () => HttpResponse.error()))
    onlineManager.setOnline(false)
    await ask()

    expect(await screen.findByRole('alert')).toHaveTextContent('Revisa tu conexión')
  })
})

describe('question', () => {
  it.each(['', '   '])('rejects an empty question without asking the API: "%s"', async (text) => {
    const { handler, bodies } = answerWith(buildAnswer())
    server.use(handler)
    const { user } = await openAssistant()
    if (text) await user.type(field(), text)

    await user.click(sendButton())

    expect(await screen.findByText('Escribe tu pregunta.')).toBeInTheDocument()
    expect(field()).toBeInvalid()
    expect(field()).toHaveAccessibleDescription(/Escribe tu pregunta\./)
    expect(field()).toHaveFocus()
    expect(bodies).toEqual([])
  })

  it('rejects 501 characters, keeps them and accepts 500', async () => {
    const { handler, bodies } = answerWith(buildAnswer())
    server.use(handler)
    const { user } = await openAssistant()
    // `paste` and not `type`: it is much faster, and a `maxLength` would cut the text.
    await user.click(field())
    await user.paste('😀'.repeat(501))
    expect(screen.getByText('501/500')).toBeInTheDocument()

    await user.click(sendButton())

    expect(
      await screen.findByText('La pregunta supera los 500 caracteres. Acórtala.'),
    ).toBeInTheDocument()
    expect(field()).toHaveValue('😀'.repeat(501))
    expect(bodies).toEqual([])

    await user.clear(field())
    await user.paste('😀'.repeat(500))
    expect(screen.getByText('500/500')).toBeInTheDocument()
    await user.click(sendButton())

    await screen.findByText(buildAnswer().answer)
    expect(bodies).toEqual([{ question: '😀'.repeat(500) }])
    expect(screen.getByText('0/500')).toBeInTheDocument()
  })

  it('is sent with Enter', async () => {
    server.use(answerWith(buildAnswer()).handler)
    const { user } = await openAssistant()

    await user.type(field(), `${QUESTION}{Enter}`)

    expect(await screen.findByText(buildAnswer().answer)).toBeInTheDocument()
    expect(field()).toHaveValue('')
  })

  it('gets no new line from the Enter that sends it', async () => {
    server.use(failWith(503, 'ai_unavailable'))
    const { user } = await openAssistant()

    await user.type(field(), `${QUESTION}{Enter}`)

    await screen.findByRole('alert')
    expect(field()).toHaveValue(QUESTION)
  })

  it('gets a new line with Shift+Enter', async () => {
    const { handler, bodies } = answerWith(buildAnswer())
    server.use(handler)
    const { user } = await openAssistant()

    await user.type(field(), 'uno{Shift>}{Enter}{/Shift}dos')

    expect(field()).toHaveValue('uno\ndos')
    expect(bodies).toEqual([])
  })

  it('is not sent by the Enter that confirms an IME text', async () => {
    const { handler, bodies } = answerWith(buildAnswer())
    server.use(handler)
    const { user } = await openAssistant()
    await user.type(field(), QUESTION)

    const enter = createEvent.keyDown(field(), { key: 'Enter', isComposing: true })
    fireEvent(field(), enter)
    await delay(50)

    expect(enter.defaultPrevented).toBe(false)
    expect(bodies).toEqual([])
  })
})

describe('memory', () => {
  it('keeps the history and the draft when the panel closes', async () => {
    server.use(answerWith(buildAnswer()).handler)
    const { user } = await ask()
    await screen.findByText(buildAnswer().answer)
    await user.type(field(), 'Otra duda')

    await user.click(closeButton())
    await user.click(await launcher())

    expect(turns()).toHaveLength(1)
    expect(field()).toHaveValue('Otra duda')
  })

  it('forgets the questions when the customer leaves the view', async () => {
    server.use(answerWith(buildAnswer()).handler)
    const { user, queryClient } = await ask()
    await screen.findByText(buildAnswer().answer)
    await user.click(closeButton())

    await user.click(screen.getByRole('link', { name: 'Operador' }))
    await screen.findByRole('heading', { name: 'Historial de verificaciones' })
    await waitFor(() => {
      expect(queryClient.getMutationCache().getAll()).toEqual([])
    })
    await user.click(screen.getByRole('link', { name: 'Cliente' }))
    await user.click(await launcher())

    expect(turns()).toHaveLength(0)
  })
})
