/** `/uebersicht`: the chosen case; without a choice between several of them, the people and their years. */
import { useEffect } from 'react';
import { Link, useSearchParams } from 'react-router';
import { buttonClass } from '../ui';
import { PeoplePage } from '../people/PeoplePage';
import { ImportCase } from './CaseActions';
import { CaseSkeleton, CaseView } from './CaseView';
import { selectedCase } from './model';
import { d } from './texts';
import { useCases } from './useCases';
import './dashboard.css';

function NoCase() {
  return (
    <div className="db db-none">
      <div>
        <h1 className="question">{d.emptyTitle}</h1>
        <p className="db-lead">{d.emptyText}</p>
        <div className="db-buttons">
          <Link to="/start" className={buttonClass('primary')}>
            {d.startCheck}
          </Link>
          <ImportCase variant="secondary" />
        </div>
      </div>
    </div>
  );
}

export function DashboardPage() {
  const cases = useCases();
  const [params] = useSearchParams();
  useEffect(() => {
    document.title = `${d.nav.overview} | opensteuer`;
  }, []);
  const all = cases.data ?? [];
  const selected = selectedCase(all, params.get('fall'));
  if (cases.isError) {
    return (
      <div className="db">
        <h1 className="sr-only">{d.nav.overview}</h1>
        <p className="db-error" role="alert">
          {d.loadFailed}
        </p>
      </div>
    );
  }
  if (cases.isPending) return <CaseSkeleton />;
  if (all.length > 1 && !selected) return <PeoplePage />;
  return selected ? <CaseView key={selected.id} caseId={selected.id} /> : <NoCase />;
}
