// Where suggestions appear: one on the overview, one beside a step of the questions, and on the page with the
// tips how far costs are from the amount from which on they count. Everything can be put away for good.

import { useState } from 'react';
import { Link } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../api';
import { Mascot } from '../components/Mascot';
import { useAdvice, useInterviewState, useSaving } from '../hooks';
import { signOf, toCents } from '../money';
import { HOUSEHOLD, type Case, type Step } from '../plan';
import { take } from '../savings/taken';
import { TipPicture } from '../savings/Teaser';
import type { Saving } from '../types';
import { Button, buttonClass, Fold, Icon, Thing } from '../ui';
import { atStep, best, euro, limitAt, missing, type Near } from './rules';
import './suggest.css';
import { g } from './texts';

/** Puts a suggestion away for good, in this case. */
export function usePutAway(id: number) {
  const update = useInterviewState(id);
  return (key: string) => update((before) => ({ advice_hidden: [...(before.advice_hidden ?? []), key] }));
}

const TABS = { burden: 'health', work: 'job', capital: 'capital' } as const;
const LIMIT_THINGS = { burden: 'medicine', work: 'toolbox', capital: 'coins' } as const;

/** On the overview: the one thing most worth a look, and the way to all tips. */
export function Suggested({ c, steps, all, allLabel }: { c: Case; steps: Step[]; all: string; allLabel: string }) {
  const { id, year } = c.assessment;
  const list = useAdvice(year).data;
  const before = c.result?.balance?.total;
  const saving = useSaving(id, [], before !== undefined);
  const putAway = usePutAway(id);
  // Not before the limits are known: the suggestion would change under the finger.
  if (!list || (before !== undefined && saving.isPending)) return null;
  const found = best(c, steps, list, saving.data);
  if (!found) return null;
  const limit = 'near' in found ? found.near : null;
  const tip = 'tip' in found ? found.tip : null;
  const title = limit?.title ?? `${tip?.advice.title}${tip?.about ? `, ${tip.about}` : ''}`;
  const reason = 'why' in found ? found.why : null;
  const key = limit?.key ?? (tip?.key as string);
  return (
    <section className="sv-teaser" aria-labelledby="savings">
      <h2 id="savings">{g.title}</h2>
      <div className="card sg-one" data-tab={tip?.group ?? (limit && TABS[limit.kind])}>
        <Link to={limit ? limitLink(limit, id, all) : (tip?.to ?? all)} className="sv-link" onClick={() => tip && before && take(id, { key: tip.key, title: tip.advice.title, before })}>
          {tip ? <TipPicture tip={tip} /> : <Thing name={limit ? LIMIT_THINGS[limit.kind] : 'coins'} />}
          <span className="sv-words">
            <strong>{title}</strong>
            {reason && <span className="sg-why">{reason}</span>}
            <span>{limit?.text ?? tip?.advice.text}</span>
          </span>
          <Icon name="next" size={20} />
        </Link>
        <Button variant="quiet" className="sg-away" aria-label={g.notMineFor(title)} onClick={() => putAway(key)}>
          {g.notMine}
        </Button>
      </div>
      <Link to={all} className={buttonClass('secondary')}>
        {allLabel}
      </Link>
    </section>
  );
}

const limitLink = ({ question }: Near, id: number, all: string) => (question ? `/fall/${id}/los?frage=${encodeURIComponent(question)}` : all);

/** Beside a step: a limit almost reached, else the tile or question that fits answers given before. Without
 *  either the tip of the step stays. */
export function StepSuggestion({ c, steps, step, active, children }: { c: Case; steps: Step[]; step: Step; active: string | null; children?: React.ReactNode }) {
  const { id, year } = c.assessment;
  const list = useAdvice(year).data;
  const limit = limitAt(step);
  const saving = useSaving(id, [], limit !== null && c.result?.balance != null).data;
  const putAway = usePutAway(id);
  const gap = limit && saving && gapAt(limit, saving);
  const key = limit && `near_${limit.kind}@${limit.owner}`;
  if (gap && key && !c.assessment.interview.advice_hidden?.includes(key)) {
    return (
      <Said title={g[limit.kind].near(missing(gap))} onAway={() => putAway(key)}>
        <strong>{g[limit.kind].near(missing(gap))}</strong>
        <p>{g[limit.kind].nearText}</p>
        <Ideas kind={limit.kind} year={year} />
      </Said>
    );
  }
  // A tile just tapped has its own tip.
  const found = active === null && list ? atStep(c, steps, step, list) : null;
  if (!found) return children;
  return (
    <Said title={found.tip.advice.title} onAway={() => putAway(found.tip.key)}>
      <p>{found.text}</p>
    </Said>
  );
}

/** What is missing; null when nothing is, or when more costs bring nothing. */
function gapAt({ kind, owner }: { kind: 'burden' | 'work'; owner: string }, saving: Saving): string | null {
  const costs = kind === 'burden' ? saving.burden : saving.work[owner === HOUSEHOLD ? (Object.keys(saving.work)[0] ?? '') : owner];
  return costs && signOf(costs.gap) > 0 && signOf(costs.saves ?? '0') > 0 ? costs.gap : null;
}

function Said({ title, onAway, children }: { title: string; onAway: () => void; children: React.ReactNode }) {
  return (
    <aside className="tip sg-said" aria-label={g.title}>
      <Mascot size={32} />
      <div>
        {children}
        <Button variant="quiet" className="sg-away" aria-label={g.notMineFor(title)} onClick={onAway}>
          {g.notMine}
        </Button>
      </div>
    </aside>
  );
}

/** Where receipts that are easily forgotten can be found. */
export function Ideas({ kind, year }: { kind: 'burden' | 'work'; year: number }) {
  return (
    <Fold className="sg-ideas" label={g[kind].where}>
      <ul>
        {g[kind].ideas.map((idea) => (
          <li key={idea}>{idea}</li>
        ))}
      </ul>
      <p>{g[kind].only(year)}</p>
    </Fold>
  );
}

/** How far costs of illness and the like are from the part people bear themselves. */
export function BurdenMeter({ burden, year }: { burden: NonNullable<Saving['burden']>; year: number }) {
  const { costs, share, gap, saves } = burden;
  const over = signOf(gap) === 0;
  return (
    <section>
      <h2>{g.burden.title}</h2>
      <p className="sv-meter">
        <span className="sv-meter-text">{over ? missing(costs) : g.burden.meter(missing(costs), missing(share))}</span>
        <span className="sv-meter-bar" aria-hidden="true">
          <span style={{ width: `${over ? 100 : Number((toCents(costs) * 100n) / toCents(share))}%` }} />
        </span>
      </p>
      <p>{over ? g.burden.over : g.burden.gap(missing(gap))}</p>
      {saves && signOf(saves) > 0 && <p>{g.burden.rate(euro(saves))}</p>}
      <Ideas kind="burden" year={year} />
    </section>
  );
}

/** Small donations below the amount everybody gets. */
export function SpecialGap({ gap }: { gap: string }) {
  return (
    <section>
      <h2>{g.special.title}</h2>
      <p>{g.special.gap(missing(gap))}</p>
      <p>{g.special.ideas}</p>
    </section>
  );
}

/** Interest taxed like wages: one tap asks for it, another one takes it back. */
export function CapitalChoice({ id, capital }: { id: number; capital: NonNullable<Saving['capital']> }) {
  const client = useQueryClient();
  const [state, setState] = useState<'idle' | 'busy' | 'failed'>('idle');
  if (signOf(capital.saves) <= 0) return null;
  const amount = euro(capital.saves);
  const choose = async () => {
    setState('busy');
    try {
      await api.claim(id, 'capital_tariff_check', !capital.claimed);
      await Promise.all(['result', 'saving', 'overview', 'why', 'dashboard-result'].map((name) => client.invalidateQueries({ queryKey: [name, id] })));
      setState('idle');
    } catch {
      setState('failed');
    }
  };
  return (
    <section>
      <h2>{g.capital.title}</h2>
      <p>{capital.claimed ? g.capital.done(amount) : g.capital.text(amount)}</p>
      <div>
        <Button variant={capital.claimed ? 'quiet' : 'secondary'} disabled={state === 'busy'} onClick={() => void choose()}>
          {capital.claimed ? g.capital.undo : g.capital.take}
        </Button>
      </div>
      {state === 'failed' && (
        <p role="alert" className="ui-field-error">
          {g.capital.failed}
        </p>
      )}
    </section>
  );
}
