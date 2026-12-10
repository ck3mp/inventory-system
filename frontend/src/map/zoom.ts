// Zooming the phone's map: pinch with two fingers, or choose a bin and the map zooms to
// it. The map gets wider inside a scrolling box, so panning is ordinary scrolling and the
// tiles' container queries show names once there is room.

import { useEffect, useLayoutEffect, useRef, useState, type RefObject } from 'react'

export const MAX_ZOOM = 3
/** How far choosing a bin zooms in. */
export const FOCUS_ZOOM = 2

export function clampZoom(zoom: number): number {
  return Math.min(MAX_ZOOM, Math.max(1, zoom))
}

/** The scroll offset that keeps the point under the fingers (`focal`, from the box's edge) still. */
export function zoomAround(scroll: number, focal: number, from: number, to: number): number {
  return Math.max(0, (scroll + focal) * (to / from) - focal)
}

/** Safari's pinch events: not in the DOM's types. */
interface GestureEvent extends UIEvent {
  scale: number
  clientX: number
  clientY: number
}

function behaviour(): ScrollBehavior {
  return window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'
}

/**
 * The zoom for a map in `viewport`. With a `focus` (the chosen bin), zooms in and scrolls
 * it to the middle; without one, shows the whole drawer.
 */
export function useZoom(viewport: RefObject<HTMLElement | null>, enabled: boolean, focus: string | null) {
  const [zoom, setZoom] = useState(() => (focus ? FOCUS_ZOOM : 1))
  const zoomRef = useRef(zoom)
  const pendingScroll = useRef<{ left: number; top: number } | null>(null)

  // A new focus zooms in (or, with none, back out) as part of the same render.
  const [lastFocus, setLastFocus] = useState(focus)
  if (focus !== lastFocus) {
    setLastFocus(focus)
    setZoom((z) => (focus ? Math.max(z, FOCUS_ZOOM) : 1))
  }

  useEffect(() => {
    zoomRef.current = zoom
  }, [zoom])

  useLayoutEffect(() => {
    const box = viewport.current
    if (!box || !enabled) return
    if (pendingScroll.current) {
      box.scrollTo?.(pendingScroll.current)
      pendingScroll.current = null
      return
    }
    const target = focus && box.querySelector<HTMLElement>(`[data-focus="${focus}"]`)
    if (!target) return
    box.scrollTo?.({
      left: target.offsetLeft + target.offsetWidth / 2 - box.clientWidth / 2,
      top: target.offsetTop + target.offsetHeight / 2 - box.clientHeight / 2,
      behavior: behaviour(),
    })
  }, [viewport, zoom, focus, enabled])

  useEffect(() => {
    const box = viewport.current
    if (!box || !enabled) return
    let from = 1
    let focal = { x: 0, y: 0 }
    let scroll = { left: 0, top: 0 }
    const start = (e: Event) => {
      e.preventDefault() // the map zooms, not the page
      const g = e as GestureEvent
      const rect = box.getBoundingClientRect()
      from = zoomRef.current
      focal = { x: g.clientX - rect.left, y: g.clientY - rect.top }
      scroll = { left: box.scrollLeft, top: box.scrollTop }
    }
    const change = (e: Event) => {
      e.preventDefault()
      const to = clampZoom(from * (e as GestureEvent).scale)
      pendingScroll.current = {
        left: zoomAround(scroll.left, focal.x, from, to),
        top: zoomAround(scroll.top, focal.y, from, to),
      }
      setZoom(to)
    }
    const end = (e: Event) => e.preventDefault()
    box.addEventListener('gesturestart', start)
    box.addEventListener('gesturechange', change)
    box.addEventListener('gestureend', end)
    return () => {
      box.removeEventListener('gesturestart', start)
      box.removeEventListener('gesturechange', change)
      box.removeEventListener('gestureend', end)
    }
  }, [viewport, enabled])

  return { zoom: enabled ? zoom : 1, reset: () => setZoom(1) }
}
