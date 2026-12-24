import type { ReactNode } from 'react'
import { useUser } from './useUser'

export const RequireUser = ({ children, fallback = null }: { children: ReactNode; fallback?: ReactNode }) =>
  useUser() ? <>{children}</> : fallback
