import { useDrawerView } from '../drawer'
import { plural } from '../format'
import { ComingSoon, Screen } from './Screen'

// The screens still to build, each saying what it will do. Phase 7 builds Find, Levels
// and Bins; phase 8 builds Add and Improve.

export function FindScreen() {
  const view = useDrawerView()
  const drawer = view?.derived?.drawer ?? view?.document.drawers?.[0]
  const summary = view?.summary
  return (
    <Screen title="Find" subtitle={drawer && summary ? `${drawer.name} · ${plural(summary.bins, 'bin')}` : undefined}>
      <ComingSoon icon="find" title="Search">
        Find a bin by its name, contents, keywords or code, even with a typo. Choosing one shows
        it on the map, with what to lift first.
      </ComingSoon>
    </Screen>
  )
}

export function LevelsScreen() {
  return (
    <Screen title="Levels">
      <ComingSoon icon="levels" title="Level by level">
        Each level of the drawer on its own: the bins that start there, and taller ones coming up
        from below.
      </ComingSoon>
    </Screen>
  )
}

export function BinsScreen() {
  return (
    <Screen title="Bins">
      <ComingSoon icon="bins" title="Every bin">
        All the bins in one list, sorted and filtered by category, usage, level, on top, buried
        or no home.
      </ComingSoon>
    </Screen>
  )
}

export function AddScreen() {
  return (
    <Screen title="Add">
      <ComingSoon icon="add" title="Add a bin">
        Give its size, how often you use it and its category, then choose from the best free
        spots, with what each would cover.
      </ComingSoon>
    </Screen>
  )
}

export function ImproveScreen() {
  return (
    <Screen title="Improve">
      <ComingSoon icon="improve" title="Better spots">
        Moves that would make the drawer easier to use, biggest gain first, each applied with one
        tap and checked like any other change.
      </ComingSoon>
    </Screen>
  )
}
