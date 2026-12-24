import { createBrowserRouter, Navigate } from 'react-router'
import { RequireUser } from './auth/RequireUser'
import Spinner from './components/Spinner'
import { PATHS } from './config/paths'
import AccountLayout from './layouts/AccountLayout'
import { Help } from './pages/Help'
import { Home } from './pages/Home'
import { Orders } from '@shop/pages/Orders'
import Partner from './pages/Partner'
import { Profile } from './pages/Profile'
// import Old from './pages/Old'

const partner = document.body.dataset.partner

export const router = createBrowserRouter([
  { path: '/', element: <Home /> },
  {
    path: PATHS.orders.list,
    element: (
      <RequireUser fallback={<Spinner />}>
        <Orders />
      </RequireUser>
    ),
  },
  { path: PATHS.orders.archive, element: <RequireUser><Orders archived /></RequireUser> },
  { path: PATHS.orders.one, lazy: () => import('./pages/Order') },
  // { path: '/old', element: <Old /> },
  { path: '/start', element: <Navigate to="/" replace /> },
  { path: `/partners/${partner}`, element: <Partner /> },
  {
    path: '/account',
    element: <RequireUser><AccountLayout /></RequireUser>,
    children: [
      { index: true, element: <Profile /> },
      { path: 'settings', lazy: { Component: async () => (await import('./pages/Settings')).Settings } },
    ],
  },
  { path: '/help/*', element: <Help /> },
])
