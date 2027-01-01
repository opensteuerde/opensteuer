/** The quickest way to begin: what another year of the same people, or a saved file, already knows. */
import { Link } from 'react-router';
import { ImportCase } from '../dashboard/CaseActions';
import { caseLink, otherYearLink } from '../dashboard/links';
import { useCases } from '../dashboard/useCases';
import { useYears } from '../hooks';
import { peopleOf, sourceFor, startable } from '../people/model';
import type { Assessment } from '../types';
import { buttonClass, Icon, Thing } from '../ui';
import { st } from './texts';

/** So many people stand here; the page about people has all of them. */
const SHOWN = 3;

/** What can be taken over for this year, or for the one after the newest. */
export function useTakeOver(year: number): { name: string; source: Assessment; year: number }[] {
  const years = useYears().data;
  const cases = useCases().data ?? [];
  if (!years) return [];
  return peopleOf(cases).flatMap((people) => {
    const { next } = startable(people, years.years, years.deadlines);
    const goal = people.cases.some((a) => a.year === year) ? next : year;
    return goal === null ? [] : [{ name: people.label, source: sourceFor(people, goal), year: goal }];
  });
}

export function TakeOver({ items }: { items: ReturnType<typeof useTakeOver> }) {
  return (
    <section className="st-take" aria-labelledby="take">
      <div>
        <h2 id="take">{st.take.title}</h2>
        <p>{st.take.text}</p>
      </div>
      <ul>
        {items.slice(0, SHOWN).map(({ name, source, year }) => (
          <li key={source.id}>
            <Link to={otherYearLink(source.id, year)}>
              <Thing name="application" />
              <span>
                <strong>{name}</strong>
                <span>{st.take.from(year, source.year)}</span>
              </span>
              <Icon name="next" size={20} />
            </Link>
          </li>
        ))}
      </ul>
      {items.length > SHOWN && (
        <Link to="/personen" className={buttonClass('link')}>
          {st.take.all}
        </Link>
      )}
    </section>
  );
}

export function FromFile({ year }: { year: number }) {
  return (
    <section className="st-file" aria-labelledby="from-file">
      <Thing name="application" />
      <div>
        <h2 id="from-file">{st.take.file}</h2>
        <p>{st.take.fileText}</p>
        <ImportCase variant="secondary" leadTo={(a) => (a.year < year ? otherYearLink(a.id, year) : caseLink(a.id))} />
      </div>
    </section>
  );
}
