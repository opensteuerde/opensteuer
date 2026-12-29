/** An account at Mein ELSTER takes days, so it is mentioned long before it is needed. */
import type { Assessment } from '../types';
import { Button, buttonClass } from '../ui';
import { useAccountAnswer } from './api';
import { f } from './texts';

export function AccountHint({ assessment }: { assessment: Assessment }) {
  const answer = useAccountAnswer(assessment);
  if (assessment.interview.elster_account || assessment.submission) return null;
  return (
    <aside className="card filing-hint">
      <div>
        <h2>{f.hint.title}</h2>
        <p>{f.hint.text}</p>
      </div>
      <div>
        <a href="https://www.elster.de/eportal/registrierung-auswahl" target="_blank" rel="noreferrer" className={buttonClass('secondary')}>
          {f.hint.link}
        </a>
        <Button variant="quiet" onClick={() => answer(true)}>
          {f.hint.yes}
        </Button>
      </div>
    </aside>
  );
}
