import type { RouteObject } from 'react-router'
import BinsScreen from './screens/BinsScreen'
import FindScreen from './screens/FindScreen'
import MapScreen from './screens/MapScreen'
import AddScreen from './screens/AddScreen'
import ImproveScreen from './screens/ImproveScreen'
import MoveScreen from './screens/MoveScreen'
import { AppError, Home, NotFound } from './screens/Problems'
import Shell from './shell/Shell'

// Every page of the app. The server answers any path outside /api with index.html, so
// each of these can be opened, bookmarked and reloaded directly.
export const routes: RouteObject[] = [
  {
    element: <Shell />,
    errorElement: <AppError />,
    children: [
      { index: true, element: <Home /> },
      { path: 'find', element: <FindScreen /> },
      { path: 'map', element: <MapScreen /> },
      { path: 'levels/:level?', element: <MapScreen levels /> },
      { path: 'bins', element: <BinsScreen /> },
      { path: 'add', element: <AddScreen /> },
      { path: 'move/:code', element: <MoveScreen /> },
      { path: 'improve', element: <ImproveScreen /> },
      { path: '*', element: <NotFound /> },
    ],
  },
]
