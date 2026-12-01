import { useMutation } from '@tanstack/react-query'

import { ApiError, postJson } from '../../shared/api/http-client'
import { z } from '../../shared/zod'

/** The API stops at 15 s. The rest is a margin, so a stuck connection does not block the chat. */
const TIMEOUT_MS = 20_000

const answerSchema = z.object({
  answered: z.boolean(),
  answer: z.string(),
  sources: z.array(z.object({ id: z.string(), question: z.string() })),
})

export type Answer = z.infer<typeof answerSchema>

function parseAnswer(body: unknown): Answer {
  const result = answerSchema.safeParse(body)
  if (!result.success) throw new ApiError('Unexpected answer payload')
  return result.data
}

export async function askQuestion(question: string): Promise<Answer> {
  const controller = new AbortController()
  const timer = setTimeout(() => {
    controller.abort()
  }, TIMEOUT_MS)
  try {
    return await postJson('/api/v1/faq/questions', { question }, parseAnswer, {
      signal: controller.signal,
    })
  } catch (error) {
    if (controller.signal.aborted) throw new ApiError('Timed out', { code: 'ai_unavailable' })
    throw error
  } finally {
    clearTimeout(timer)
  }
}

export function useAskQuestion() {
  return useMutation({
    mutationFn: askQuestion,
    // By default, TanStack Query pauses a mutation while offline and sends it later on its own.
    networkMode: 'always',
    // Each question spends Gemini quota, so only the customer sends it again.
    retry: false,
    // The cache would keep the question for five minutes after leaving the view.
    gcTime: 0,
  })
}
