import { onlineManager } from '@tanstack/react-query'
import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { delay, http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { renderApp } from '../../test/render'
import { server } from '../../test/server'
import {
  buildVerification,
  respondWith,
  respondWithProblem,
  VERIFICATIONS_URL,
} from '../../test/verification'

const MAX_BYTES = 5 * 1024 * 1024
const EMAIL = 'maria.fernandez@correo.com'

function imageFile(name = 'dni-frontal.jpg', { type = 'image/jpeg', size = 1024 } = {}): File {
  return new File([new Uint8Array(size)], name, { type })
}

const emailInput = () => screen.getByLabelText('Correo electrónico')
const documentInput = () => screen.getByLabelText<HTMLInputElement>('Documento de identidad')
const submitButton = () => screen.getByRole('button', { name: 'Procesar documento' })
const resultPanel = () => screen.getByRole('region', { name: /Datos extraídos|No pudimos/ })

async function renderPage() {
  // `applyAccept: false`: a person can choose any file with the "all files" option of the dialog.
  const user = userEvent.setup({ applyAccept: false })
  renderApp()
  await screen.findByRole('heading', { name: 'Verifica tu identidad' })
  return user
}

async function submitValidForm() {
  const user = await renderPage()
  await user.type(emailInput(), EMAIL)
  await user.upload(documentInput(), imageFile())
  await user.click(submitButton())
  return user
}

/** Counts the submissions and never answers. */
function holdSubmissions() {
  const requests: string[] = []
  server.use(
    http.post(VERIFICATIONS_URL, async ({ request }) => {
      requests.push(request.url)
      await delay('infinite')
      return HttpResponse.json(buildVerification(), { status: 201 })
    }),
  )
  return requests
}

describe('form', () => {
  it('shows the capture guidance and an empty result', async () => {
    await renderPage()

    expect(screen.getByText('El DNI debe ocupar la foto')).toBeInTheDocument()
    expect(screen.getByText('Colócalo sobre un fondo liso')).toBeInTheDocument()
    expect(documentInput()).toHaveAccessibleDescription(/JPG o PNG · máx\. 5 MB/)
    expect(within(resultPanel()).getByText('Aún no hay resultados')).toBeInTheDocument()
  })

  it('asks for the email and the document, and focuses the email', async () => {
    const requests = holdSubmissions()
    const user = await renderPage()

    await user.click(submitButton())

    expect(await screen.findByText('Ingresa tu correo electrónico.')).toBeInTheDocument()
    expect(emailInput()).toHaveAccessibleDescription('Ingresa tu correo electrónico.')
    expect(emailInput()).toBeInvalid()
    expect(emailInput()).toHaveFocus()
    expect(documentInput()).toHaveAccessibleDescription(/Adjunta una foto de tu DNI\./)
    expect(documentInput()).toBeInvalid()
    expect(requests).toHaveLength(0)
  })

  it('focuses the document when it is the only thing missing', async () => {
    const user = await renderPage()

    await user.type(emailInput(), EMAIL)
    await user.click(submitButton())

    await waitFor(() => {
      expect(documentInput()).toHaveFocus()
    })
  })

  it('rejects an invalid email until it is corrected', async () => {
    const requests = holdSubmissions()
    const user = await renderPage()
    await user.upload(documentInput(), imageFile())

    await user.type(emailInput(), 'maria@')
    await user.click(submitButton())

    expect(await screen.findByText(/Ingresa un correo válido/)).toBeInTheDocument()
    expect(requests).toHaveLength(0)

    await user.type(emailInput(), 'correo.com')

    await waitFor(() => {
      expect(emailInput()).toBeValid()
    })
  })

  it.each([
    ['a PDF', imageFile('dni.pdf', { type: 'application/pdf' }), /no es JPG ni PNG/],
    ['over 5 MB', imageFile('grande.jpg', { size: MAX_BYTES + 1 }), /supera los 5 MB/],
  ])('warns about a file that is %s when it is attached', async (_, file, warning) => {
    const requests = holdSubmissions()
    const user = await renderPage()
    await user.type(emailInput(), EMAIL)

    await user.upload(documentInput(), file)

    expect(await screen.findByText(warning)).toBeInTheDocument()
    expect(documentInput()).toBeInvalid()
    expect(screen.queryByRole('img', { name: /Vista previa/ })).not.toBeInTheDocument()

    await user.click(submitButton())
    expect(requests).toHaveLength(0)
  })

  it.each([
    ['a PNG', imageFile('dni.png', { type: 'image/png' })],
    ['exactly 5 MB', imageFile('limite.jpg', { size: MAX_BYTES })],
  ])('accepts a file that is %s', async (_, file) => {
    const user = await renderPage()

    await user.upload(documentInput(), file)

    expect(await screen.findByText(file.name)).toBeInTheDocument()
    expect(documentInput()).toBeValid()
  })

  it('shows the name, size and preview of the attached image', async () => {
    const user = await renderPage()

    await user.upload(documentInput(), imageFile('dni-frontal.jpg', { size: 1_887_437 }))

    expect(await screen.findByText('dni-frontal.jpg')).toBeInTheDocument()
    expect(screen.getByText('1,8 MB')).toBeInTheDocument()
    expect(documentInput()).toHaveAccessibleDescription(/dni-frontal\.jpg/)
    expect(
      within(resultPanel()).getByRole('img', { name: 'Vista previa del documento' }),
    ).toHaveAttribute('src', 'blob:preview')
  })

  it('shows small files in KB', async () => {
    const user = await renderPage()

    await user.upload(documentInput(), imageFile('dni.jpg', { size: 40_960 }))

    expect(await screen.findByText('40 KB')).toBeInTheDocument()
  })

  it('releases the preview when the image changes', async () => {
    const revoke = vi.spyOn(URL, 'revokeObjectURL')
    const user = await renderPage()
    await user.upload(documentInput(), imageFile('primera.jpg'))
    await screen.findByText('primera.jpg')
    revoke.mockClear()

    await user.upload(documentInput(), imageFile('segunda.jpg'))

    expect(await screen.findByText('segunda.jpg')).toBeInTheDocument()
    expect(screen.queryByText('primera.jpg')).not.toBeInTheDocument()
    expect(revoke).toHaveBeenCalledExactlyOnceWith('blob:preview')
  })

  it('accepts a dropped file instead of letting the browser open it', async () => {
    await renderPage()

    const dragOver = fireEvent.dragOver(documentInput())
    const drop = fireEvent.drop(documentInput(), {
      dataTransfer: { files: [imageFile('arrastrada.jpg')] },
    })

    expect(await screen.findByText('arrastrada.jpg')).toBeInTheDocument()
    // `false` means that `preventDefault` was called.
    expect([dragOver, drop]).toEqual([false, false])
  })

  it('ignores a drop without files', async () => {
    await renderPage()

    fireEvent.drop(documentInput(), { dataTransfer: { files: [] } })

    expect(screen.getByText('Arrastra tu documento o haz clic')).toBeInTheDocument()
    expect(documentInput()).toBeValid()
  })
})

describe('while a submission is processed', () => {
  it('shows the progress and locks the form', async () => {
    holdSubmissions()
    await submitValidForm()

    expect(await within(resultPanel()).findByRole('status')).toHaveTextContent(
      'Procesando tu documento…',
    )
    expect(screen.getByRole('button', { name: 'Procesando…' })).toHaveAttribute(
      'aria-disabled',
      'true',
    )
    expect(emailInput()).toHaveAttribute('readonly')
    expect(documentInput()).toBeDisabled()
  })

  it('keeps the focus on the button, and pressing it again sends nothing', async () => {
    const requests = holdSubmissions()
    const user = await submitValidForm()
    const button = await screen.findByRole('button', { name: 'Procesando…' })
    expect(button).toHaveFocus()

    await user.keyboard('{Enter}')
    await user.click(button)
    await delay(50)

    expect(requests).toHaveLength(1)
    expect(button).toHaveFocus()
    expect(within(resultPanel()).getByRole('status')).toBeInTheDocument()
    expect(emailInput()).toBeValid()
    expect(documentInput()).toHaveAttribute('aria-invalid', 'false')
  })

  it('ignores a dropped file', async () => {
    holdSubmissions()
    await submitValidForm()
    await screen.findByRole('button', { name: 'Procesando…' })

    fireEvent.drop(documentInput(), { dataTransfer: { files: [imageFile('otra.jpg')] } })

    expect(screen.queryByText('otra.jpg')).not.toBeInTheDocument()
    expect(screen.getByText('dni-frontal.jpg')).toBeInTheDocument()
  })

  it('sends a single request when the form is submitted twice in a row', async () => {
    const requests = holdSubmissions()
    const user = await renderPage()
    await user.type(emailInput(), EMAIL)
    await user.upload(documentInput(), imageFile())

    // Both events arrive before React can render the progress.
    const button = submitButton()
    fireEvent.click(button)
    fireEvent.click(button)

    await screen.findByRole('button', { name: 'Procesando…' })
    await waitFor(() => {
      expect(requests).toHaveLength(1)
    })
    await delay(50)
    expect(requests).toHaveLength(1)
  })
})

describe('result', () => {
  it('shows a verified attempt with its data, score and breakdown', async () => {
    server.use(respondWith(buildVerification()))
    await submitValidForm()

    expect(await screen.findByText('Verificado')).toBeInTheDocument()
    expect(
      screen.getByText('El documento alcanza el puntaje de verificación y no tiene marcas.'),
    ).toBeInTheDocument()
    const fields = screen
      .getAllByRole('term')
      .map((term) => [term.textContent, term.nextElementSibling?.textContent])
    expect(fields).toEqual([
      ['Nombre completo', 'María Fernández Torres'],
      ['N.º de DNI', '70154892'],
      ['Dígito verificador', '8'],
      ['Fecha de nacimiento', '14/05/1994'],
      ['Fecha de vencimiento', '20/08/2031'],
      // 15:42 UTC is 10:42 in Lima, whatever the time zone of the browser is.
      ['Registrado', '29/11/2026, 10:42'],
    ])
    expect(resultPanel()).toHaveTextContent('Puntaje de lectura100/100')
    const checks = within(screen.getByRole('list', { name: 'Comprobaciones' }))
    expect(checks.getAllByRole('listitem').map((check) => check.textContent)).toEqual([
      'Dígito verificadorCumple35/35',
      'Formato del nombreCumple30/30',
      'Rostro en la imagenCumple20/20',
      'Nitidez de la imagenCumple15/15',
    ])
    expect(screen.getByText('Sin marcas')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Vista previa del documento' })).toBeInTheDocument()
  })

  it('moves the focus to the result, which is below the form on a phone', async () => {
    server.use(respondWith(buildVerification()))
    await submitValidForm()

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: 'Datos extraídos' })).toHaveFocus()
    })
  })

  it('does not take the focus when the page opens', async () => {
    await renderPage()

    expect(document.body).toHaveFocus()
  })

  it('shows an attempt in review with its failed check and its flags', async () => {
    server.use(
      respondWith(
        buildVerification({
          status: 'IN_REVIEW',
          reason: 'FLAGGED',
          score: 65,
          checks: [
            { type: 'CHECK_DIGIT', passed: false, points: 0, maxPoints: 35 },
            { type: 'NAME', passed: true, points: 30, maxPoints: 30 },
          ],
          flags: [
            'EMAIL_MISMATCH',
            'CHECK_DIGIT_MISMATCH',
            'DOCUMENT_EXPIRED',
            'AGE_UNVERIFIABLE',
            'VALIDITY_UNVERIFIABLE',
          ],
        }),
      ),
    )
    await submitValidForm()

    expect(await screen.findByText('En revisión')).toBeInTheDocument()
    expect(screen.getByText('El intento tiene al menos una marca.')).toBeInTheDocument()
    expect(screen.getByText('No cumple').closest('li')).toHaveTextContent(
      'Dígito verificadorNo cumple0/35',
    )
    const flags = within(screen.getByRole('list', { name: 'Marcas' }))
    expect(flags.getAllByRole('listitem').map((flag) => flag.textContent)).toEqual([
      'Correo distinto',
      'Dígito verificador inconsistente',
      'Documento vencido',
      'Edad no verificable',
      'Vigencia no verificable',
    ])
    expect(screen.queryByText('Sin marcas')).not.toBeInTheDocument()
  })

  it.each([
    ['REJECTED', 'LOW_SCORE', 'El puntaje de lectura es menor que el mínimo requerido.'],
    ['REJECTED', 'UNDER_AGE', 'El titular del documento es menor de edad.'],
    ['IN_REVIEW', 'SCORE_BELOW_VERIFICATION', 'El puntaje de lectura no alcanza para verificar el documento.'],
  ] as const)('explains a %s attempt with reason %s', async (status, reason, text) => {
    server.use(respondWith(buildVerification({ status, reason })))
    await submitValidForm()

    expect(await screen.findByText(text)).toBeInTheDocument()
    expect(
      screen.getByText(status === 'REJECTED' ? 'Rechazado' : 'En revisión'),
    ).toBeInTheDocument()
  })

  it('says which fields could not be read', async () => {
    server.use(
      respondWith(
        buildVerification({
          document: {
            fullName: '',
            dni: '70154892',
            checkDigit: null,
            birthDate: null,
            expiryDate: null,
          },
        }),
      ),
    )
    await submitValidForm()

    expect(await screen.findAllByText('No se pudo leer')).toHaveLength(4)
  })

  it('is removed when another document is chosen', async () => {
    server.use(respondWith(buildVerification()))
    const user = await submitValidForm()
    await screen.findByText('Verificado')

    await user.upload(documentInput(), imageFile('otra.jpg'))

    expect(await screen.findByText('otra.jpg')).toBeInTheDocument()
    expect(screen.queryByText('Verificado')).not.toBeInTheDocument()
    expect(submitButton()).toHaveAttribute('aria-disabled', 'false')
  })
})

describe('privacy', () => {
  it('does not keep the email and the photo in memory after leaving the view', async () => {
    server.use(respondWith(buildVerification()))
    const user = userEvent.setup()
    const { queryClient } = renderApp()
    await user.type(await screen.findByLabelText('Correo electrónico'), EMAIL)
    await user.upload(documentInput(), imageFile())
    await user.click(submitButton())
    await screen.findByText('Verificado')
    expect(queryClient.getMutationCache().getAll()).toHaveLength(1)

    await user.click(screen.getByRole('link', { name: 'Operador' }))

    await waitFor(() => {
      expect(queryClient.getMutationCache().getAll()).toHaveLength(0)
    })
  })
})

describe('error', () => {
  it('explains a blurry image, marks the document and offers another photo', async () => {
    server.use(respondWithProblem(422, 'blurry_image'))
    const user = await submitValidForm()

    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('La imagen está borrosa')
    expect(alert).toHaveTextContent(
      'Toma otra foto con el DNI enfocado y vuelve a intentarlo. No se registró ningún dato.',
    )
    expect(screen.getByRole('heading', { name: 'No pudimos procesar la imagen' })).toHaveFocus()
    expect(documentInput()).toBeInvalid()
    expect(documentInput()).toHaveAccessibleDescription(
      /La imagen está borrosa\. Elige otra foto\./,
    )
    expect(resultPanel()).not.toHaveTextContent('Puntaje de lectura')

    const openDialog = vi.spyOn(documentInput(), 'click')
    await user.click(screen.getByRole('button', { name: 'Elegir otra foto' }))
    expect(openDialog).toHaveBeenCalledOnce()

    await user.upload(documentInput(), imageFile('nitida.jpg'))
    await waitFor(() => {
      expect(documentInput()).toBeValid()
    })
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  // A browser fires no event for the file that the input already has.
  it('lets the person choose the same file again', async () => {
    const user = await renderPage()

    await user.upload(documentInput(), imageFile())

    expect(await screen.findByText('dni-frontal.jpg')).toBeInTheDocument()
    expect(documentInput().files).toHaveLength(0)
  })

  it('keeps the form ready to try again when the service is not available', async () => {
    server.use(respondWithProblem(503, 'ai_unavailable', { headers: { 'Retry-After': '30' } }))
    const user = await submitValidForm()

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Vuelve a intentarlo en 30 segundos. No se registró ningún dato.',
    )
    expect(
      screen.getByRole('heading', { name: 'No pudimos procesar la solicitud' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Elegir otra foto' })).not.toBeInTheDocument()
    expect(documentInput()).toBeValid()

    server.use(respondWith(buildVerification()))
    await user.click(submitButton())

    expect(await screen.findByText('Verificado')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('marks the email when the API rejects it, until it changes', async () => {
    server.use(
      respondWithProblem(422, 'validation_error', {
        errors: [{ field: 'email', message: 'The email address is not valid' }],
      }),
    )
    const user = await submitValidForm()

    expect(await screen.findByRole('alert')).toHaveTextContent('Revisa los datos ingresados')
    expect(emailInput()).toBeInvalid()
    expect(documentInput()).toBeValid()
    expect(screen.queryByText(/The email address/)).not.toBeInTheDocument()

    await user.type(emailInput(), '.pe')
    await waitFor(() => {
      expect(emailInput()).toBeValid()
    })
  })

  it('marks the document when the API rejects it', async () => {
    server.use(
      respondWithProblem(422, 'validation_error', {
        errors: [{ field: 'document', message: 'Field required' }],
      }),
    )
    await submitValidForm()

    await screen.findByRole('alert')
    expect(documentInput()).toHaveAccessibleDescription(/El documento no es válido/)
    expect(emailInput()).toBeValid()
  })

  describe('without a connection', () => {
    afterEach(() => {
      onlineManager.setOnline(true)
    })

    it('fails at once instead of sending the photo later', async () => {
      server.use(http.post(VERIFICATIONS_URL, () => HttpResponse.error()))
      onlineManager.setOnline(false)
      await submitValidForm()

      expect(await screen.findByRole('alert')).toHaveTextContent('Revisa tu conexión.')
      expect(submitButton()).toHaveAttribute('aria-disabled', 'false')
    })
  })
})
