/** `/`: the landing page for visitors without a case, the dashboard for everyone else. */
import { Navigate } from 'react-router';
import { useCases } from '../dashboard/useCases';
import { useEdition } from '../edition';
import { LandingPage } from './LandingPage';

export function Home() {
  const cases = useCases();
  // Whoever has the app does not have to be won over.
  if (useEdition()?.app) return <Navigate to="/uebersicht" replace />;
  if (cases.isPending) return <div style={{ minHeight: '100vh', background: 'var(--page)' }} />;
  if (cases.data && cases.data.length > 0) return <Navigate to="/uebersicht" replace />;
  return <LandingPage />;
}

export function Info() {
  const cases = useCases();
  return <LandingPage hasCase={(cases.data?.length ?? 0) > 0} />;
}
