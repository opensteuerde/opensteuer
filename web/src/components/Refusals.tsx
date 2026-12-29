import { Link } from 'react-router';
import type { Case, Step } from '../plan';
import { refusalAbout, refusalLink } from '../refusals';
import { t } from '../texts';
import type { Refusal } from '../types';
import { Status } from '../ui';

interface Props {
  id: number;
  refusals: Refusal[];
  case: Case;
  steps: Step[];
  /** Beside the question that caused them the reasons need no way there. */
  atQuestion?: boolean;
}

/** What is not possible, why, and what to do about it, with the way to the answer that caused it. */
export function Refusals({ id, refusals, case: c, steps, atQuestion = false }: Props) {
  return (
    <div className="refusals">
      <ul>
        {refusals.map((refusal) => {
          const about = refusalAbout(c.assessment, c.catalogue, c.values, refusal);
          const link = atQuestion ? null : refusalLink(id, steps, c.catalogue, refusal);
          return (
            <li key={`${refusal.code}/${refusal.key}/${refusal.entity}`}>
              <Status tone={refusal.kind === 'entries' ? 'missing' : 'neutral'}>{t.refusal.kinds[refusal.kind]}</Status>
              <p className="refusal-title">{refusal.title}</p>
              {about && <p className="refusal-about">{about}</p>}
              <p>{refusal.text}</p>
              <p>{refusal.action}</p>
              {link && (
                <Link to={link} aria-label={`${t.refusal.toAnswer}: ${about || refusal.title}`}>
                  {t.refusal.toAnswer}
                </Link>
              )}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
