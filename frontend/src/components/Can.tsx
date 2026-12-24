import { useQueryClient } from '@tanstack/react-query'
import type { ReactNode } from 'react'

/** The public demo account looks but changes nothing. The server enforces this; the screens only leave the buttons out. */
export const useViewer = () => (useQueryClient().getQueryData(['me']) as any)?.role === 'viewer'
export const Can = ({ children, otherwise = null }: { children: ReactNode; otherwise?: ReactNode }) => <>{useViewer() ? otherwise : children}</>
