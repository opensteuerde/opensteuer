import { t } from '../texts';

/** The shape of a question until the case is there. */
export function Waiting() {
  return (
    <div className="flow flow--waiting" role="status">
      <span className="sr-only">{t.loading}</span>
      <div className="step-head" aria-hidden="true">
        <i />
        <i />
      </div>
      <b aria-hidden="true" />
    </div>
  );
}
