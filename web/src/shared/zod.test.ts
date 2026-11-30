import { describe, expect, it } from 'vitest'

import { z } from './zod'

describe('zod', () => {
  it('does not compile schemas with `new Function`, which the CSP blocks', () => {
    expect(z.config().jitless).toBe(true)
  })
})
