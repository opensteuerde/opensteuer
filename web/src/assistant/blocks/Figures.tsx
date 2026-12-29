// Blocks to look at: the result, a sum, a comparison and a date.

import { useId, type ReactNode } from 'react';
import { Link } from 'react-router';
import { useCountUp } from '../../components/useCountUp';
import { absMoney, signOf, toCents } from '../../money';
import { Icon } from '../../ui';
import { Accept } from './Accept';
import { b, balanceText, balanceWord, euros } from './texts';
import type { BreakdownBlock, CompareBlock, Day, DeadlineBlock, ResultBlock } from './types';

/** An amount that counts up from zero when it appears. The real one is there for assistive technology at once. */
export function Counting({ amount }: { amount: string }) {
  const counted = useCountUp(amount) ?? amount;
  return (
    <>
      <span aria-hidden="true">{euros(counted)}</span>
      <span className="sr-only">{euros(amount)}</span>
    </>
  );
}

/** Length of an amount as a share of the longest one, in percent. */
const share = (part: string, whole: string) => `${Number((toCents(part) * 1000n) / toCents(whole)) / 10}%`;

export function Result({ block, caseId, onLeave }: { block: ResultBlock; caseId: number; onLeave: () => void }) {
  const id = useId();
  const most = block.deductions[0]?.amount;
  return (
    <section className="answer-block" aria-labelledby={id}>
      <div className="block-sheet">
        <h3 id={id}>{b.result.title(block.balance, block.year)}</h3>
        <strong className="block-figure">
          <Counting amount={absMoney(block.balance)} />
        </strong>
        <dl className="block-pair">
          <div>
            <dt>{b.result.tax}</dt>
            <dd>{euros(block.tax)}</dd>
          </div>
          <div>
            <dt>{b.result.paid}</dt>
            <dd>{euros(block.paid)}</dd>
          </div>
        </dl>
      </div>
      {most !== undefined && (
        <div className="block-below">
          <h4>{b.result.deductions}</h4>
          <dl className="block-bars">
            {block.deductions.map((item) => (
              <div key={item.label}>
                <dt>{item.label}</dt>
                <dd>{euros(item.amount)}</dd>
                <span className="block-bar" aria-hidden="true">
                  <span style={{ width: share(item.amount, most) }} />
                </span>
              </div>
            ))}
          </dl>
        </div>
      )}
      <Link to={`/uebersicht?fall=${caseId}`} className="block-link" onClick={onLeave}>
        {b.result.open}
        <Icon name="next" />
      </Link>
    </section>
  );
}

/** What stands behind a figure, folded away. */
function More({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="block-more">
      <summary>
        {label}
        <Icon name="chevron" />
      </summary>
      <div>{children}</div>
    </details>
  );
}

export function Breakdown({ block }: { block: BreakdownBlock }) {
  const id = useId();
  return (
    <section className="answer-block" aria-labelledby={id}>
      <h3 id={id} className="sr-only">
        {block.label}
      </h3>
      <dl className="block-sum">
        {block.parts.map((part, at) => (
          <div key={at}>
            <dt>{part.label}</dt>
            <dd>
              {part.op === 'subtract' && (
                <>
                  <span className="sr-only">{b.breakdown.minus} </span>
                  <span aria-hidden="true">− </span>
                </>
              )}
              {part.op === 'add' && at > 0 && (
                <>
                  <span className="sr-only">{b.breakdown.plus} </span>
                  <span aria-hidden="true">+ </span>
                </>
              )}
              {part.amount === null ? part.text : euros(part.amount)}
            </dd>
          </div>
        ))}
        <div className="block-total">
          <dt>{block.balance ? balanceWord(block.amount) : block.label}</dt>
          <dd>{euros(block.balance ? absMoney(block.amount) : block.amount)}</dd>
        </div>
      </dl>
      {block.hidden && <p className="block-note">{b.breakdown.hidden}</p>}
      {(block.explanation || block.rules.length > 0 || block.citation) && (
        <More label={b.breakdown.why}>
          {block.explanation && <p>{block.explanation}</p>}
          {block.rules.map((rule) => (
            <p key={rule.label}>
              {rule.label}: <strong>{rule.text}</strong> <span className="meta">({rule.citation})</span>
            </p>
          ))}
          {block.citation && <p className="meta">{block.citation}</p>}
        </More>
      )}
    </section>
  );
}

/** "+ 132 €" with the words that say for whom. */
export function Difference({ amount }: { amount: string }) {
  const sign = signOf(amount);
  if (sign === 0) return <strong className="block-figure block-figure--words">{b.compare.same}</strong>;
  return (
    <>
      <strong className="block-figure">
        <Counting amount={absMoney(amount)} />
      </strong>
      <span>{sign > 0 ? b.compare.better : b.compare.worse}</span>
    </>
  );
}

export function Compare({ block, caseId }: { block: CompareBlock; caseId: number }) {
  const id = useId();
  return (
    <section className="answer-block" aria-labelledby={id}>
      <h3 id={id} className="sr-only">
        {b.compare.title}
      </h3>
      {block.difference !== null && (
        <p className="block-sheet">
          <Difference amount={block.difference} />
        </p>
      )}
      {block.reason && <p className="block-note">{block.reason}</p>}
      <div className="block-below">
        <dl className="block-sum">
          {block.now !== null && (
            <div>
              <dt>{b.compare.now}</dt>
              <dd>{balanceText(block.now)}</dd>
            </div>
          )}
          <div>
            <dt>{b.compare.then}</dt>
            <dd>{balanceText(block.then)}</dd>
          </div>
        </dl>
        <h4>{b.compare.assumed}</h4>
        <dl className="block-sum">
          {block.changes.map((change) => (
            <div key={change.key}>
              <dt>{change.question}</dt>
              <dd>{change.shown}</dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="block-actions">
        <Accept caseId={caseId} facts={Object.fromEntries(block.changes.map((change) => [change.key, change.value]))} />
      </div>
    </section>
  );
}

/** "2027-08-02" -> "2. August 2027". */
const longDate = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

export function Deadline({ block }: { block: DeadlineBlock }) {
  const id = useId();
  const { must, year, last, voluntary } = block;
  const day = (value: Day) => <time dateTime={value.date}>{longDate(value.date)}</time>;
  return (
    <section className="answer-block" aria-labelledby={id}>
      <div className="block-date">
        <h3 id={id}>{must === null ? b.deadline.ifMust : must ? b.deadline.must(year) : b.deadline.voluntary(year)}</h3>
        <strong className="block-figure">{day(last)}</strong>
        <span className={`block-days${last.days < 0 ? ' block-days--over' : ''}`}>{b.deadline.left(last.days)}</span>
      </div>
      {voluntary && (
        <p className="block-line">
          <span>{b.deadline.otherwise}</span>
          <span>{day(voluntary)}</span>
        </p>
      )}
      <More label={b.deadline.why}>
        <p>{[last, voluntary].flatMap((value) => value?.citation ?? []).join(' · ')}</p>
      </More>
    </section>
  );
}
