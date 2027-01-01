import { t } from '../texts';

/** The shape of a page with a heading and lines below it, until its data is there. */
export function PageWaiting() {
  return (
    <div className="page page-waiting" role="status">
      <span className="sr-only">{t.loading}</span>
      <i aria-hidden="true" />
      <b aria-hidden="true" />
      <b aria-hidden="true" />
    </div>
  );
}
