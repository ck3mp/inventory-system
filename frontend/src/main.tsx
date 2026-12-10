import '@fontsource-variable/inter/wght.css'
import './styles/tokens.css'
import './styles/global.css'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { createBrowserRouter } from 'react-router'
import App from './App'
import { newQueryClient } from './drawer'
import { routes } from './routes'

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <App router={createBrowserRouter(routes)} client={newQueryClient()} />
  </StrictMode>,
)
