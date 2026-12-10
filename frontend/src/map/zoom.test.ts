import { describe, expect, it } from 'vitest'
import { clampZoom, MAX_ZOOM, zoomAround } from './zoom'

describe('zooming the phone map', () => {
  it('keeps the point under the fingers still', () => {
    // 100 px from the left edge, not scrolled: at twice the size that point is 200 px in
    expect(zoomAround(0, 100, 1, 2)).toBe(100)
    expect(zoomAround(50, 100, 1, 2)).toBe(200)
    expect(zoomAround(200, 100, 2, 1)).toBe(50)
  })

  it('never scrolls before the start', () => {
    expect(zoomAround(10, 100, 2, 1)).toBe(0)
  })

  it('stays between the whole drawer and the closest zoom', () => {
    expect(clampZoom(0.4)).toBe(1)
    expect(clampZoom(2.5)).toBe(2.5)
    expect(clampZoom(9)).toBe(MAX_ZOOM)
  })
})
