import { Link, Navigate, isRouteErrorResponse, useRouteError } from 'react-router'
import { useIsPhone } from '../media'
import { Card, Screen } from './Screen'
import s from './Problems.module.css'

/** The start page: Find on the iPhone, the map on desktop and iPad. */
export function Home() {
  return <Navigate to={useIsPhone() ? '/find' : '/map'} replace />
}

export function NotFound() {
  return (
    <Screen title="Page not found">
      <Card>
        <p>There's nothing at this address.</p>
        <p>
          <Link to="/">Go to the start</Link>
        </p>
      </Card>
    </Screen>
  )
}

/** Shown in place of the whole app if a screen fails. */
export function AppError() {
  const error = useRouteError()
  const detail = isRouteErrorResponse(error)
    ? `${error.status} ${error.statusText}`
    : error instanceof Error
      ? error.message
      : String(error)
  return (
    <main className={s.page}>
      <Card title="Something went wrong">
        <p className={s.detail}>{detail}</p>
        <button className={s.button} onClick={() => window.location.reload()}>
          Reload
        </button>
      </Card>
    </main>
  )
}
