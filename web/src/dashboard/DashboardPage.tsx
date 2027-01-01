/** `/uebersicht`: the chosen case; without a choice between several of them, the people and their years. */
import { useEffect } from 'react';
import { useSearchParams } from 'react-router';
import { Failed } from '../components/Failed';
import { PeoplePage } from '../people/PeoplePage';
import { CaseSkeleton, CaseView } from './CaseView';
import { selectedCase } from './model';
import { NoCase } from './NoCase';
import { d } from './texts';
import { useCases } from './useCases';
import './dashboard.css';

export function DashboardPage() {
  const cases = useCases();
  const [params] = useSearchParams();
  useEffect(() => {
    document.title = `${d.nav.overview} | opensteuer`;
  }, []);
  const all = cases.data ?? [];
  const selected = selectedCase(all, params.get('fall'));
  if (cases.isError) {
    return <Failed />;
  }
  if (cases.isPending) return <CaseSkeleton />;
  if (all.length > 1 && !selected) return <PeoplePage />;
  return selected ? <CaseView key={selected.id} caseId={selected.id} /> : <NoCase />;
}
