import { QueryClientProvider, type QueryClient } from '@tanstack/react-query'
import { RouterProvider, type RouterProviderProps } from 'react-router/dom'

/** The app, given its router and query client so tests can pass their own. */
export default function App({ router, client }: { router: RouterProviderProps['router']; client: QueryClient }) {
  return (
    <QueryClientProvider client={client}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  )
}
