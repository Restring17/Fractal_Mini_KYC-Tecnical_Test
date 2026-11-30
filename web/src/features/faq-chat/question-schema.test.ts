import { describe, expect, it } from 'vitest'

import { countCharacters, questionSchema } from './question-schema'

function errorOf(question: string): string | undefined {
  return questionSchema.safeParse({ question }).error?.issues[0]?.message
}

describe('countCharacters', () => {
  it.each([
    ['', 0],
    ['  hola \n', 4],
    ['¿Qué?', 5],
    // Two UTF-16 units, but one character for the API.
    ['😀😀', 2],
  ])('counts "%s" like the API', (text, expected) => {
    expect(countCharacters(text)).toBe(expected)
  })
})

describe('questionSchema', () => {
  it('removes the spaces around the question', () => {
    expect(questionSchema.parse({ question: ' \n¿Qué foto subo? ' })).toEqual({
      question: '¿Qué foto subo?',
    })
  })

  it.each(['', '   ', '\n'])('rejects an empty question: %j', (question) => {
    expect(errorOf(question)).toBe('Escribe tu pregunta.')
  })

  it.each([
    ['letters', 'a'.repeat(500)],
    ['emojis', '😀'.repeat(500)],
    ['letters and outer spaces', ` ${'a'.repeat(500)} `],
  ])('accepts 500 characters: %s', (_, question) => {
    expect(errorOf(question)).toBeUndefined()
  })

  it.each([
    ['letters', 'a'.repeat(501)],
    ['emojis', '😀'.repeat(501)],
  ])('rejects 501 characters: %s', (_, question) => {
    expect(errorOf(question)).toBe('La pregunta supera los 500 caracteres. Acórtala.')
  })
})
