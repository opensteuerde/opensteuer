/** Nothing started yet: what comes, and the one thing to do. */
import { Link } from 'react-router';
import { buttonClass, Picture } from '../ui';
import { ImportCase } from './CaseActions';
import { d } from './texts';
import './dashboard.css';

export function NoCase() {
  return (
    <div className="db db-none">
      <section className="db-first" data-tab="about" aria-labelledby="first">
        <div>
          <h1 className="question" id="first">
            {d.emptyTitle}
          </h1>
          <p>{d.emptyText}</p>
          <div className="db-buttons">
            <Link to="/start" className={buttonClass('primary', 'on-sheet')}>
              {d.startCheck}
            </Link>
            <ImportCase variant="secondary" />
          </div>
        </div>
        <Picture group="about" />
      </section>
    </div>
  );
}
