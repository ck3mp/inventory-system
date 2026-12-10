import { describe, expect, it } from 'vitest'
import { makeSearch } from './search'
import { sampleModel } from './test/helpers'

const search = makeSearch(sampleModel().bins)
const codes = (query: string) => search(query).map((info) => info.code)

describe('find', () => {
  it('forgives typos', () => {
    expect(codes('screwdrivr')[0]).toBe('T1')
    expect(codes('batteris')).toContain('B1')
  })

  it('puts a code first, typed in any case', () => {
    expect(codes('m2')[0]).toBe('M2')
  })

  it('finds a bin by a code it used to have', () => {
    expect(codes('U4')[0]).toBe('U3')
  })

  it('matches contents and keywords', () => {
    expect(codes('dupont')).toContain('E3')
  })

  it('finds nothing for an empty box', () => {
    expect(search('   ')).toEqual([])
  })
})
