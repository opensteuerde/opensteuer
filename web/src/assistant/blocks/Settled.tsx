import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { useCase } from '../../useCase';
import { Icon } from '../../ui';
import { b } from './texts';

/** Shows a result only where the pages show one too: not while the wage certificate has gaps or something rules it out. */
export function Settled({ caseId, onLeave, children }: { caseId: number; onLeave: () => void; children: ReactNode }) {
  const { loaded, failed } = useCase(caseId);
  if (!loaded && !failed) return null;
  if (loaded && !loaded.status.certificateMissing && loaded.status.refusals.length === 0) return children;
  const certificate = loaded?.status.certificateMissing && loaded.status.refusals.length === 0;
  return (
    <section className="answer-block" aria-label={b.unsettled.title}>
      <div className="block-below">
        <p className="block-lead">{b.unsettled.title}</p>
        <p>{certificate ? b.unsettled.certificate : b.unsettled.other}</p>
      </div>
      <Link to={certificate ? `/fall/${caseId}/los` : `/uebersicht?fall=${caseId}`} className="block-link" onClick={onLeave}>
        {certificate ? b.unsettled.goOn : b.result.open}
        <Icon name="next" />
      </Link>
    </section>
  );
}
