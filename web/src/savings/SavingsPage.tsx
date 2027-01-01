// What could still lower the taxes of this return, sorted by what it brings, and a short list for the next
// year. Every amount is the difference of two calculations of the kernel; without one the tip says what it
// depends on.

import { PageWaiting } from '../components/PageWaiting';
import { Failed } from '../components/Failed';
import { useEffect, useRef, useState } from 'react';
import { Link, useLocation, useParams } from 'react-router';
import { useAdvice, useInterviewState, useResult, useSaving } from '../hooks';
import { absMoney, formatMoney, fromCents, signOf, toCents } from '../money';
import { labelOf } from '../questions';
import { t } from '../texts';
import type { Advice, Saving, WorkCosts, Worth } from '../types';
import { Button, buttonClass, Fold } from '../ui';
import { TipPicture } from './Teaser';
import { useCase, type LoadedCase } from '../useCase';
import { Hands } from '../voice/Hands';
import { VoicePage } from '../voice/mode';
import { phrases } from '../voice/phrases';
import { stepPath } from '../flow/names';
import { fitting, isHidden, type Fitting } from './advice';
import { EarlierYears } from '../suggest/EarlierYears';
import { ranked, why } from '../suggest/rules';
import { BurdenMeter, CapitalChoice, Ideas, SpecialGap } from '../suggest/Suggestions';
import { Round, roundLeft, setRound } from './Round';
import './savings.css';
import { forgetTaken, take, takenTip, type Taken } from './taken';
import { s } from './texts';

const NOW_SHOWN = 6;
const LATER_SHOWN = 4;
/** In `interview.seen` once the page was open, so that the flow leads here only once. */
export const SAVINGS_SEEN = 'sparen';

/** "1230.00" -> "1.230 €": the amounts here are rounded, cents would pretend to be exact. */
const euro = (amount: string) => formatMoney(amount).replace(',00', '');

export function SavingsPage() {
  const id = Number(useParams().id);
  const { loaded, failed, missing } = useCase(id);
  const advice = useAdvice(loaded?.case.assessment.year);
  if (failed || advice.isError) return <Failed missing={missing} />;
  if (!loaded || !advice.data) return <PageWaiting />;
  return (
    <VoicePage year={loaded.case.assessment.year} id={id} names={[]} begun>
      <Tips key={id} id={id} loaded={loaded} advice={advice.data} />
    </VoicePage>
  );
}

function Tips({ id, loaded, advice }: { id: number; loaded: LoadedCase; advice: Advice[] }) {
  const { case: c, steps, result, status } = loaded;
  const { year, entities, interview } = c.assessment;
  const balance = result?.balance?.total;
  const ready = balance !== undefined && status.open === 0 && status.refusals.length === 0;
  const all = fitting(c, steps, advice);
  const possible = all.filter((tip) => tip.to !== null);
  const saving = useSaving(id, possible.map((tip) => ({ id: tip.advice.id, owner: tip.owner })), balance !== undefined);
  const update = useInterviewState(id);
  const seen = interview.seen?.includes(SAVINGS_SEEN) ?? false;
  useEffect(() => {
    if (!seen) update((before) => ({ seen: [...(before.seen ?? []), SAVINGS_SEEN] }));
  }, [seen, update]);

  const now = ranked(c, possible.filter((tip) => !isHidden(c, tip)), saving.data);
  // The years that can still be filed have their own block.
  const ahead = all.filter((tip) => tip.to === null && tip.advice.id !== 'earlier_years');
  const later = ranked(c, ahead.filter((tip) => !isHidden(c, tip)), saving.data);
  const hidden = possible.length + ahead.length - now.length - later.length;
  const change = useChange(id, ready ? balance : undefined, all);
  const work = Object.entries(saving.data?.work ?? {});
  // Only tips that bring something, or of which nobody can say it, are worth a question of their own.
  const worthAsking = now.filter((tip) => tip.advice.depends || signOf(saving.data?.worth[tip.key]?.saves ?? '0') > 0);
  const [left, setLeft] = useState<number | null>(() => roundLeft(id));
  // Only on the way to the result; who opens the page wants to see the list.
  const onTheWay = useRef((useLocation().state as { round?: boolean } | null)?.round === true && !seen);
  const settled = saving.data !== undefined;
  const askable = worthAsking.length;
  useEffect(() => {
    if (!onTheWay.current || !ready || !settled) return;
    onTheWay.current = false;
    setRound(id, askable);
    setLeft(roundLeft(id));
  }, [id, ready, settled, askable]);
  const goOn = (to: number) => {
    setRound(id, to);
    setLeft(roundLeft(id));
  };
  const asked = ready && left !== null ? worthAsking[0] : undefined;
  const heading = useRef<HTMLHeadingElement>(null);
  const putAway = (tip: Fitting) => {
    update((before) => ({ advice_hidden: [...(before.advice_hidden ?? []), tip.key] }));
    // The button is gone with its row.
    heading.current?.focus({ preventScroll: true });
  };
  const couple = saving.data?.couple;
  const onward = ready ? stepPath(id, 'summary') : `/fall/${id}/los`;
  return (
    <div className="page sv">
      <header className="page-head">
        <div>
          <h1 className="question">{asked ? s.round.title : s.title}</h1>
          <p>{asked ? s.round.intro : now.length > 0 ? s.intro : s.introNone}</p>
        </div>
        <Link to={onward} className={buttonClass('secondary')}>
          {ready ? s.toResult : s.goOn}
        </Link>
      </header>
      <Hands text={phrases.saving} />
      <div role="status" className="sv-status">
        {change && <Change change={change} />}
      </div>
      {asked && left !== null ? (
        <Round
          tip={asked}
          left={Math.min(left, askable)}
          worth={<WorthOf tip={asked} saving={saving.data} />}
          onTake={() => {
            setRound(id, left - 1);
            if (balance) take(id, { key: asked.key, title: asked.advice.title, before: balance });
          }}
          onAway={() => {
            goOn(left - 1);
            putAway(asked);
          }}
          onList={() => goOn(0)}
        />
      ) : (
        <>
      <div className="sv-columns">
        {possible.length > 0 && (
          <section className="sv-now" aria-labelledby="now">
            <h2 id="now" ref={heading} tabIndex={-1}>
              {s.now(year)}
            </h2>
            {balance === undefined && <p className="sv-note">{s.amountsLater}</p>}
            {balance !== undefined && saving.isPending && <p className="sv-note">{s.computing}</p>}
            {saving.isError && <p className="sv-note">{s.amountsFailed}</p>}
            <List tips={now} shown={NOW_SHOWN}>
              {(tip) => (
                <>
                  <Link to={tip.to ?? ''} className="sv-link" onClick={() => balance && take(id, { key: tip.key, title: tip.advice.title, before: balance })}>
                    <TipPicture tip={tip} />
                    <Words tip={tip} reason={why(c, tip, saving.data)} />
                    <WorthOf tip={tip} saving={saving.data} />
                  </Link>
                  <Button variant="quiet" className="sv-away" aria-label={s.notMineFor(tip.advice.title)} onClick={() => putAway(tip)}>
                    {s.notMine}
                  </Button>
                </>
              )}
            </List>
            {hidden > 0 && (
              <p className="sv-note">
                {s.putAway(hidden)}{' '}
                <Button variant="link" onClick={() => update(() => ({ advice_hidden: [] }))}>
                  {s.bringBack}
                </Button>
              </p>
            )}
          </section>
        )}
        {(work.length > 0 || couple || saving.data?.burden || saving.data?.special || saving.data?.capital) && (
          <div className="sv-side">
            {work.map(([person, costs]) => (
              <WorkMeter key={person} costs={costs} name={work.length > 1 ? labelOf(entities.find((e) => e.id === person)!, entities) : null} year={year} />
            ))}
            {saving.data?.capital && <CapitalChoice id={id} capital={saving.data.capital} />}
            {saving.data?.burden && <BurdenMeter burden={saving.data.burden} year={year} />}
            {saving.data?.special && <SpecialGap gap={saving.data.special.gap} />}
            {couple && (
              <section>
                <h2>{s.couple.title}</h2>
                <p>{coupleText(couple.difference)}</p>
              </section>
            )}
          </div>
        )}
        {later.length > 0 && (
          <section className="sv-later" aria-labelledby="later">
            <h2 id="later">{s.later}</h2>
            <List tips={later} shown={LATER_SHOWN}>
              {(tip) => (
                <>
                  <div className="sv-link">
                    <TipPicture tip={tip} />
                    <Words tip={tip} reason={why(c, tip, saving.data)} />
                  </div>
                  <Button variant="quiet" className="sv-away" aria-label={s.notMineFor(tip.advice.title)} onClick={() => putAway(tip)}>
                    {s.notMine}
                  </Button>
                </>
              )}
            </List>
          </section>
        )}
      </div>
      <EarlierYears assessment={c.assessment} balance={ready ? balance : undefined} />
      <Fold className="sv-sources" label={s.sources}>
        <ul>
          {[...new Map([...now, ...later].map((tip) => [tip.advice.id, tip.advice])).values()].map((entry) => (
            <li key={entry.id}>
              {entry.title}:{' '}
              <a href={entry.source} target="_blank" rel="noreferrer">
                {entry.citation.replaceAll('§ ', '§\u00a0')}
              </a>
            </li>
          ))}
        </ul>
      </Fold>
      <Link to={onward} className={buttonClass('primary', 'sv-on')}>
        {ready ? s.toResult : s.goOn}
      </Link>
        </>
      )}
    </div>
  );
}

function List({ tips, shown, children }: { tips: Fitting[]; shown: number; children: (tip: Fitting) => React.ReactNode }) {
  const [all, setAll] = useState(false);
  const rest = tips.length - shown;
  return (
    <>
      {tips.length > 0 && (
        <ul className="card sv-list">
          {(all ? tips : tips.slice(0, shown)).map((tip) => (
            <li key={tip.key} data-tab={tip.group}>
              {children(tip)}
            </li>
          ))}
        </ul>
      )}
      {rest > 0 && (
        <Button className="sv-more" aria-expanded={all} onClick={() => setAll(!all)}>
          {all ? s.less : s.more(rest)}
        </Button>
      )}
    </>
  );
}

function Words({ tip, reason }: { tip: Fitting; reason: string | null }) {
  return (
    <span className="sv-words">
      <strong>
        {tip.advice.title}
        {tip.about && `, ${tip.about}`}
      </strong>
      {reason && <span className="sg-why">{reason}</span>}
      <span>{tip.advice.text}</span>
    </span>
  );
}

function WorthOf({ tip, saving }: { tip: Fitting; saving: Saving | undefined }) {
  if (tip.advice.depends) return <span className="sv-worth sv-worth--open">{tip.advice.depends}</span>;
  const worth = saving?.worth[tip.key];
  // Without a result there is no amount at all, and the page says so once.
  if (worth === undefined) return null;
  if (worth === null) return <span className="sv-worth sv-worth--open">{s.worth.unknown}</span>;
  if (signOf(worth.saves) === 0) return <span className="sv-worth sv-worth--open">{s.worth.nothing}</span>;
  return (
    <span className="sv-worth">
      <strong>{worthText(worth)}</strong>
      {worth.bound === null && <span>{worth.above ? s.worth.ofHundredFrom(euro(worth.above)) : s.worth.ofHundred}</span>}
    </span>
  );
}

function worthText({ saves, bound }: Worth): string {
  const amount = euro(saves);
  if (bound === null) return s.worth.back(amount);
  return bound === 'at_least' ? s.worth.atLeast(amount) : bound === 'up_to' ? s.worth.upTo(amount) : s.worth.about(amount);
}

/** How far the work costs are from the amount everybody gets, and what a person gets back of more. */
function WorkMeter({ costs, name, year }: { costs: WorkCosts; name: string | null; year: number }) {
  const { actual, lump_sum: lump, gap, saves } = costs;
  const over = signOf(gap) === 0;
  const percent = over ? 100 : Number((toCents(actual) * 100n) / toCents(lump));
  return (
    <section>
      <h2>{name ? s.work.titleOf(name) : s.work.title}</h2>
      <p className="sv-meter">
        <span className="sv-meter-text">{over ? s.work.soFar(euro(actual)) : s.work.meter(euro(actual), euro(lump))}</span>
        <span className="sv-meter-bar" aria-hidden="true">
          <span style={{ width: `${percent}%` }} />
        </span>
      </p>
      <p>{over ? s.work.over(euro(lump)) : s.work.gap(euro(lump), euro(gap))}</p>
      {saves && signOf(saves) > 0 && <p>{over ? s.work.rateNow(euro(saves)) : s.work.rate(euro(saves))}</p>}
      {!over && <Ideas kind="work" year={year} />}
    </section>
  );
}

function coupleText(difference: string | null): string {
  if (difference === null) return s.couple.unknown;
  const sign = signOf(difference);
  if (sign === 0) return s.couple.same;
  return sign > 0 ? s.couple.joint(euro(difference)) : s.couple.separate(euro(absMoney(difference)));
}

interface Difference {
  title: string;
  /** Lower tax or higher refund since the tip was opened, exact. */
  gain: string;
}

/** Once, after a tip was opened and answered: how the result changed. */
function useChange(id: number, balance: string | undefined, tips: Fitting[]): Difference | null {
  // Only what was opened before this page: a tip clicked now is for the next visit.
  const [taken, setTaken] = useState<Taken | null>(() => takenTip(id));
  const [change, setChange] = useState<Difference | null>(null);
  const current = !useResult(id).isFetching;
  const answered = taken !== null && !tips.some((tip) => tip.key === taken.key);
  useEffect(() => {
    if (taken === null || balance === undefined || !current) return;
    forgetTaken(id);
    setTaken(null);
    if (answered) setChange({ title: taken.title, gain: fromCents(toCents(taken.before) - toCents(balance)) });
  }, [id, taken, balance, current, answered]);
  return change;
}

function Change({ change }: { change: Difference }) {
  const sign = signOf(change.gain);
  if (sign === 0) return <p className="sv-change">{s.unchanged(change.title)}</p>;
  const amount = formatMoney(absMoney(change.gain));
  return (
    <p className={`sv-change${sign > 0 ? ' sv-change--better' : ''}`}>
      <strong>{sign > 0 ? s.refund(amount) : s.lessRefund(amount)}</strong> <span>{s.because(change.title)}</span>
    </p>
  );
}
