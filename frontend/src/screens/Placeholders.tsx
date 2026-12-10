import { ComingSoon, Screen } from './Screen'

// The screens still to build, each saying what it will do: phase 8 builds Add and Improve.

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
