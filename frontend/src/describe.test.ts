import { describe, expect, it } from 'vitest'
import {
  andList,
  binLabel,
  isBuried,
  liftSteps,
  reachLine,
  rectangles,
  span,
  usageName,
  whereText,
} from './describe'
import { buildModel } from './model'
import { SAMPLE, sampleModel } from './test/helpers'

const model = sampleModel()
const get = (code: string) => model.byCode.get(code)!

describe('the drawer model', () => {
  it('has every bin with its facts, category and usage', () => {
    expect(model.bins).toHaveLength(36)
    expect([model.cols, model.rows, model.levels]).toEqual([12, 8, 4])
    const m2 = get('M2')
    expect(m2.category.name).toBe('Mains & chargers')
    expect(m2.tier?.name).toBe('Rarely')
    expect(m2.facts.placed).toBe(true)
    expect(get('Z1').tier).toBeNull() // an empty spare
  })

  it('gives a category the file doesn’t list a neutral colour', () => {
    const doc = SAMPLE.document
    const bins = doc.bins!.map((b) => (b.code === 'T1' ? { ...b, category: 'Q' } : b))
    const t1 = buildModel({ ...SAMPLE, document: { ...doc, bins } })!.byCode.get('T1')!
    expect(t1.category).toMatchObject({ id: 'Q', name: 'Q' })
  })

  it('is null when the server could work nothing out', () => {
    expect(buildModel({ ...SAMPLE, derived: null })).toBeNull()
  })
})

describe('wording', () => {
  it('writes spans and lists', () => {
    expect(span([3, 3])).toBe('3')
    expect(span([6, 8])).toBe('6–8')
    expect(andList([])).toBe('')
    expect(andList(['W2'])).toBe('W2')
    expect(andList(['W2', 'W3'])).toBe('W2 and W3')
    expect(andList(['W1', 'W2', 'W3'])).toBe('W1, W2 and W3')
  })

  it('says where a bin is and how to reach it', () => {
    expect(whereText(get('M2'))).toBe('Cols 1–2 · rows 6–8 · level 1–2')
    expect(whereText(get('X6'))).toBe('No home yet')
    expect(reachLine(get('U3'))).toBe('On top · level 2')
    expect(reachLine(get('M2'))).toBe('Lift M4, then M3')
    expect(reachLine(get('X6'))).toBe('No home yet')
    expect(isBuried(get('M2'))).toBe(true)
    expect(isBuried(get('M4'))).toBe(false)
    expect(isBuried(get('X6'))).toBe(false)
    expect(usageName(get('T1'))).toBe('Most used')
    expect(usageName(get('Z1'))).toBe('Empty spare')
  })

  it('lists the steps to take a buried bin out and put everything back', () => {
    expect(liftSteps(get('M2'))).toEqual(['Lift M4', 'Lift M3', 'Take out M2', 'Put back M3', 'Put back M4'])
    expect(liftSteps(get('M4'))).toEqual([])
    expect(liftSteps(get('X6'))).toEqual([])
  })

  it('labels each bin for screen readers', () => {
    expect(binLabel(get('W1'))).toBe('W1 Hook-up wire, on top, cols 1–2, rows 1–2, level 1')
    expect(binLabel(get('M2'))).toBe('M2 Power bricks, lift M4, then M3 to reach it, cols 1–2, rows 6–8, level 1')
    expect(binLabel(get('X6'))).toBe('X6 Label maker tape, no home yet')
  })
})

describe('the visible part of a bin', () => {
  it('is one rectangle when it can be seen whole or in a block', () => {
    expect(rectangles([[9, 1], [9, 2], [10, 1], [10, 2]])).toEqual([[9, 1, 2, 2]])
  })

  it('is split into rectangles when it is L-shaped', () => {
    expect(rectangles([[1, 1], [2, 1], [1, 2]])).toEqual([
      [1, 1, 2, 1],
      [1, 2, 1, 1],
    ])
    // A U shape: two columns joined along the front
    expect(rectangles([[1, 1], [2, 1], [3, 1], [1, 2], [3, 2]])).toEqual([
      [1, 1, 3, 1],
      [1, 2, 1, 1],
      [3, 2, 1, 1],
    ])
  })

  it('is nothing when the bin is covered', () => {
    expect(rectangles([])).toEqual([])
  })
})
