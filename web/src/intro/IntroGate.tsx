/** Before anything else a newcomer sees the introduction, once per device. */
import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';
import { useCases } from '../dashboard/useCases';
import { INTRO_PATH, introSeen } from './seen';

/** Where somebody without a case begins. */
const BEGIN = ['/start', '/uebersicht'];

export function IntroGate({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return BEGIN.includes(pathname) && !introSeen() ? <Newcomer>{children}</Newcomer> : children;
}

function Newcomer({ children }: { children: ReactNode }) {
  const cases = useCases();
  if (cases.isPending) return null;
  return cases.data?.length === 0 ? <Navigate to={INTRO_PATH} replace /> : children;
}
