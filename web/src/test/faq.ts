import { http, HttpResponse } from 'msw'

import type { Answer } from '../features/faq-chat/api'

export const QUESTIONS_URL = '*/api/v1/faq/questions'

export function buildAnswer(overrides: Partial<Answer> = {}): Answer {
  return {
    answered: true,
    answer: 'La foto debe ser JPG o PNG y pesar 5 MB como máximo.',
    sources: [
      { id: 'photo-formats', question: '¿Qué formatos de imagen se aceptan?' },
      { id: 'photo-size', question: '¿Cuánto puede pesar la foto?' },
    ],
    ...overrides,
  }
}

/** Answers each question in order, repeating the last answer, and keeps the bodies received. */
export function answerWith(...answers: Answer[]) {
  const bodies: unknown[] = []
  const handler = http.post(QUESTIONS_URL, async ({ request }) => {
    bodies.push(await request.json())
    return HttpResponse.json(answers[Math.min(bodies.length, answers.length) - 1])
  })
  return { handler, bodies }
}
