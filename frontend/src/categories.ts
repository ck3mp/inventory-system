import type { CSSProperties } from 'react'
import type { Category } from './api'

/**
 * Props for anything coloured by its category. tokens.css turns --cat-fill and --cat-ink
 * into --cat-bg, --cat-fg and --cat-edge for the current theme, so a component only
 * uses those three.
 */
export function categoryProps(
  category: Pick<Category, 'id' | 'fill' | 'ink'>,
  style?: CSSProperties,
): { 'data-cat': string; style: CSSProperties } {
  const colours: Record<string, string> = { '--cat-fill': category.fill }
  if (category.ink) colours['--cat-ink'] = category.ink
  return { 'data-cat': category.id, style: { ...style, ...colours } }
}
