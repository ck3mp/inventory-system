// The drawer as the screens use it: each bin with its facts (from the server's derived
// data), its category and its usage tier, looked up once per drawer.

import { useMemo } from 'react'
import type { Bin, Category, Counts, DrawerView, LevelView, PlacedBinFacts, UnplacedBinFacts, UsageTier, Volume } from './api'
import { useDrawerView } from './drawer'

export type Facts = PlacedBinFacts | UnplacedBinFacts

export interface BinInfo {
  code: string
  bin: Bin
  facts: Facts
  category: Category
  /** null for an empty spare bin */
  tier: UsageTier | null
}

export interface PlacedBin extends BinInfo {
  facts: PlacedBinFacts
}

export interface DrawerModel {
  name: string
  cols: number
  rows: number
  levels: number
  /** In the file's order. */
  bins: BinInfo[]
  byCode: Map<string, BinInfo>
  categories: Category[]
  /** The category for empty spares: the only bins that may have no usage. */
  sparesCategory: string
  tiers: UsageTier[]
  levelViews: LevelView[]
  /** [col, row] of empty floor squares */
  free: [number, number][]
  counts: Counts
  volume: Volume
}

/** The most a short name can be. About 15 characters fit on the map; this leaves room to choose. */
export const SHORT_NAME_MAX = 24

/** A category the file uses but doesn't list still gets a neutral colour, from the tokens. */
function unlisted(id: string): Category {
  return { id, name: id, fill: 'var(--cat-unlisted-fill)', ink: 'var(--cat-unlisted-ink)' }
}

/** null when the file is too broken for the server to work anything out. */
export function buildModel(view: DrawerView): DrawerModel | null {
  const derived = view.derived
  if (!derived) return null
  const categories = view.document.categories ?? []
  const tiers = view.document.usage_tiers ?? []
  const categoryOf = new Map(categories.map((c) => [c.id, c]))
  const tierOf = new Map(tiers.map((t) => [t.tier, t]))
  const bins: BinInfo[] = []
  for (const bin of view.document.bins ?? []) {
    const facts = derived.bins[bin.code]
    if (!facts) continue
    bins.push({
      code: bin.code,
      bin,
      facts,
      category: categoryOf.get(bin.category) ?? unlisted(bin.category),
      tier: bin.usage == null ? null : (tierOf.get(bin.usage) ?? null),
    })
  }
  return {
    name: derived.drawer.name,
    cols: derived.drawer.cols,
    rows: derived.drawer.rows,
    levels: derived.drawer.levels,
    bins,
    byCode: new Map(bins.map((b) => [b.code, b])),
    categories,
    sparesCategory: derived.spares_category,
    tiers,
    levelViews: derived.levels,
    free: derived.free_cells,
    counts: derived.counts,
    volume: derived.volume,
  }
}

/**
 * The bin with this code now, or else the one that had it before, so an old link still
 * works after a new category, which never reuses a code. A renumber can give a bin's old
 * code to another bin; the link then opens that one.
 */
export function findBin(model: DrawerModel, code: string): BinInfo | undefined {
  return model.byCode.get(code) ?? model.bins.find((info) => info.bin.previous_codes?.includes(code))
}

export function isPlaced(info: BinInfo): info is PlacedBin {
  return info.facts.placed
}

/** The drawer model, rebuilt only when the drawer changes. */
export function useDrawerModel(): DrawerModel | null {
  const view = useDrawerView()
  return useMemo(() => (view ? buildModel(view) : null), [view])
}
