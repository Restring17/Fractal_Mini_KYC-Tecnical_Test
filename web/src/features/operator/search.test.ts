import { describe, expect, it } from 'vitest'

import { parseSearch } from './search'

describe('parseSearch', () => {
  it.each([
    ['', ''],
    ['   ', ''],
    ['70154892', '70154892'],
    [' 70154892 ', '70154892'],
    [' ana+kyc@correo.com ', 'ana+kyc@correo.com'],
  ])('accepts %j', (term, expected) => {
    expect(parseSearch(term)).toBe(expected)
  })

  it.each(['7015489', '701548921', '7015 4892', '７０１５４８９２', 'ana', 'ana@', '@correo.com'])(
    'rejects %j',
    (term) => {
      expect(parseSearch(term)).toBeNull()
    },
  )
})
