/** Where one is on the way: every area of the return with how much of it is answered. A phone has only the thin line. */
import { Link } from 'react-router';
import { stepPath } from '../flow/names';
import { isOpen, sectionsOf, type Section } from '../plan';
import { labelOf } from '../questions';
import { t } from '../texts';
import { Icon } from '../ui';
import type { LoadedCase } from '../useCase';

export interface Station {
  key: string;
  name: string;
  tab?: string;
  state: Section['state'];
  /** Share of its steps left behind, in percent. */
  filled: number;
  to: string;
}

/** The areas in the order they are walked; for a couple the persons, because the areas come once for each. */
export function stationsOf({ case: c, steps }: LoadedCase, current: string | null): Station[] {
  const sections = sectionsOf(c, steps, current);
  const joint = c.assessment.filing === 'joint';
  const groups = joint ? [...new Set(sections.map((s) => s.owner))].map((owner) => sections.filter((s) => s.owner === owner)) : sections.map((s) => [s]);
  return groups.map((own) => {
    const first = own[0]!;
    const inside = own.flatMap((s) => s.steps);
    const at = inside.findIndex((s) => s.id === current);
    const state = own.length === 1 ? first.state : at >= 0 ? 'current' : own.some((s) => s.state === 'missing') ? 'missing' : own.every((s) => s.state === 'done') ? 'done' : 'todo';
    const person = joint ? c.assessment.entities.find((e) => e.id === first.owner) : undefined;
    const target = inside.find((s) => isOpen(c, s)) ?? inside[0]!;
    return {
      key: first.key,
      name: joint ? (person ? labelOf(person, c.assessment.entities) : t.nav.shared) : (t.stationNames[first.group] ?? t.groupNames[first.group] ?? ''),
      tab: joint ? undefined : first.group,
      state,
      filled: state === 'done' ? 100 : at >= 0 ? Math.round((at / inside.length) * 100) : 0,
      to: target.id,
    };
  });
}

/** The step on screen within its area. */
export function placeOf({ case: c, steps }: LoadedCase, current: string | null): { at: number; of: number } | null {
  const section = sectionsOf(c, steps, current).find((s) => s.state === 'current');
  return section && section.steps.length > 1 ? { at: section.steps.findIndex((s) => s.id === current) + 1, of: section.steps.length } : null;
}

export function Stations({ id, stations }: { id: number; stations: Station[] }) {
  return (
    <nav className="stations" aria-label={t.nav.stations}>
      <ol>
        {stations.map((s) => (
          <li key={s.key} data-tab={s.tab}>
            <Link to={stepPath(id, s.to)} title={s.name} className={`station station--${s.state}`} aria-current={s.state === 'current' ? 'step' : undefined}>
              <span className="station-line">
                <span style={{ width: `${s.filled}%` }} />
              </span>
              <span className="station-name">
                {s.name}
                {s.state === 'done' && <Icon name="check" size={16} />}
                {s.state === 'missing' && <Icon name="alert" size={16} />}
              </span>
              {s.state !== 'current' && <span className="sr-only">, {t.nav.state[s.state]}</span>}
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  );
}
