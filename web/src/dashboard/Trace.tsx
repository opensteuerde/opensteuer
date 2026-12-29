/**
 * Where an amount comes from. Each step names the parts of the amount before it, down to an answer. Wide pages
 * show the steps side by side, everything else shows the way so far as a short list above the current step.
 */
import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { useExplain } from '../explain/context';
import { termOfNode } from '../explain/match';
import { ExplainButton, Terms } from '../explain/Terms';
import { buttonClass, Icon } from '../ui';
import { d } from './texts';
import { amountOf, isRefund, levelsOf, partsOf, ruleValue, targetOf, textOf, titleOf, valueOf, type Level } from './trail';
import type { Origin, Origins, Part } from './types';
import './trace.css';

export interface TraceLinks {
  /** Person of an amount, only set when a case has more than one. */
  nameOf?: (entity: string) => string | undefined;
  why?: (origin: Origin) => string;
  answer?: (key: string) => string | null;
}

interface Props extends TraceLinks {
  origins: Origins;
  path: string[];
  onPath: (path: string[]) => void;
  layout: 'columns' | 'stack';
  /** Heading of an answer; the landing page shows answers of an example. */
  answerTitle?: string;
  /** The place around it already shows name and amount of the first step. */
  hideStart?: boolean;
}

/** The one long word in narrow columns breaks where it should, also without a dictionary. */
const soft = (label: string) => label.replace('Einkommensteuer', 'Einkommen\u00ADsteuer');

function PartRow({ part, current, open, nameOf }: { part: Part; current: boolean; open: (target: string) => void; nameOf: TraceLinks['nameOf'] }) {
  const target = targetOf(part);
  const who = part.entity ? nameOf?.(part.entity) : undefined;
  const inner = (
    <>
      <span className="tr-sign" aria-hidden="true">
        {part.op === 'subtract' ? '−' : part.op === 'add' ? '+' : ''}
      </span>
      <span className="tr-part-label">
        {part.op === 'subtract' && <span className="sr-only">{d.minus} </span>}
        {soft(part.label)}
        {who && <span className="tr-who">{who}</span>}
      </span>
      <span className="tr-part-value">{valueOf(part)}</span>
      <span className="tr-chevron">{target && <Icon name="chevron" />}</span>
    </>
  );
  return (
    <li>
      {target ? (
        <button type="button" className="tr-part" aria-current={current ? 'true' : undefined} onClick={() => open(target)}>
          {inner}
        </button>
      ) : (
        <div className="tr-part">{inner}</div>
      )}
    </li>
  );
}

function AmountLevel({ origin, next, open, nameOf, why }: { origin: Origin; next?: string; open: (target: string) => void } & TraceLinks) {
  const parts = partsOf(origin);
  const text = textOf(origin);
  const term = termOfNode(useExplain().terms, origin.node);
  const sum = parts.length > 1 && parts.some((p) => p.op !== null);
  return (
    <>
      {text && (
        <p className="tr-text">
          <Terms text={text} own={term?.id} />
        </p>
      )}
      {parts.length > 0 && (
        <>
          <p className="tr-caption">{sum ? d.trace.sum : d.trace.from}</p>
          <ul className={`tr-parts${sum ? '' : ' tr-parts--plain'}`}>
            {parts.map((part, i) => (
              <PartRow key={`${part.ref ?? part.key}-${i}`} part={sum ? part : { ...part, op: null }} current={next !== undefined && targetOf(part) === next} open={open} nameOf={nameOf} />
            ))}
          </ul>
          {sum && (
            <p className="tr-part tr-total">
              <span className="tr-sign" aria-hidden="true">
                =
              </span>
              <span className="tr-part-label">{soft(titleOf(origin))}</span>
              <span className="tr-part-value">{amountOf(origin)}</span>
            </p>
          )}
        </>
      )}
      {origin.rules.length > 0 && (
        <>
          <p className="tr-caption">{d.trace.rules}</p>
          <dl className="tr-rules">
            {origin.rules.map((rule) => (
              <div key={rule.label}>
                <dt>{rule.label}</dt>
                <dd>{ruleValue(rule)}</dd>
              </div>
            ))}
          </dl>
        </>
      )}
      <p className="tr-foot">
        <ExplainButton term={term} />
        {why && <Link to={why(origin)}>{d.why}</Link>}
        {origin.citation && <span className="tr-law">{origin.citation}</span>}
      </p>
    </>
  );
}

function AnswerLevel({ part, answer }: { part: Part; answer: TraceLinks['answer'] }) {
  const link = part.key ? answer?.(part.key) : null;
  return (
    <>
      <p className="tr-question">{part.label}</p>
      <dl className="tr-places">
        {part.where && (
          <div>
            <dt>{d.trace.where}</dt>
            <dd>{part.where}</dd>
          </div>
        )}
        {part.form && (
          <div>
            <dt>{d.trace.form}</dt>
            <dd>{part.form}</dd>
          </div>
        )}
      </dl>
      {link && (
        <Link to={link} className={buttonClass('secondary')}>
          {d.trace.change}
        </Link>
      )}
    </>
  );
}

function LevelBox({ level, answerTitle, focusOnMount, children }: { level: Level; answerTitle: string; focusOnMount: boolean; children: ReactNode }) {
  const id = useId();
  const heading = useRef<HTMLHeadingElement>(null);
  // The pressed row is gone in the stacked layout, so the focus moves to what replaced it.
  useEffect(() => {
    if (focusOnMount) heading.current?.focus({ preventScroll: true });
  }, [focusOnMount]);
  const answer = level.kind === 'answer';
  return (
    <section className={`tr-level${answer ? ' tr-level--answer' : ''}`} aria-labelledby={id} data-level={level.id}>
      <h3 id={id} ref={heading} tabIndex={-1}>
        {answer ? answerTitle : titleOf(level.origin)}
      </h3>
      <p className={`tr-amount${!answer && isRefund(level.origin) ? ' tr-amount--positive' : ''}`}>{answer ? valueOf(level.part) : amountOf(level.origin)}</p>
      {children}
    </section>
  );
}

export function Trace({ origins, path, onPath, layout, answerTitle = d.trace.answer, hideStart = false, nameOf, why, answer }: Props) {
  const levels = levelsOf(origins, path);
  const scroller = useRef<HTMLDivElement>(null);
  const [moved, setMoved] = useState(false);
  const go = (next: string[]) => {
    setMoved(true);
    onPath(next);
  };
  const last = levels.at(-1)?.id;
  useLayoutEffect(() => {
    const box = scroller.current;
    if (layout === 'columns' && box) box.scrollLeft = box.scrollWidth;
  }, [layout, last, levels.length]);

  const box = (level: Level, i: number) => (
    <LevelBox key={`${i}-${level.id}`} level={level} answerTitle={answerTitle} focusOnMount={layout === 'stack' && moved}>
      {level.kind === 'amount' ? (
        <AmountLevel origin={level.origin} next={levels[i + 1]?.id} open={(target) => go([...levels.slice(0, i + 1).map((l) => l.id), target])} nameOf={nameOf} why={why} />
      ) : (
        <AnswerLevel part={level.part} answer={answer} />
      )}
    </LevelBox>
  );

  if (layout === 'columns') {
    return (
      <div className={`tr tr--columns${moved ? ' tr--moved' : ''}`} ref={scroller}>
        {levels.map(box)}
      </div>
    );
  }
  const before = levels.slice(0, -1);
  return (
    <div className={`tr tr--stack${hideStart && levels.length === 1 ? ' tr--start' : ''}`}>
      {before.length > 0 && (
        <ol className="tr-way" aria-label={d.trace.way}>
          {before.map((level, i) => (
            <li key={level.id}>
              <button type="button" onClick={() => go(levels.slice(0, i + 1).map((l) => l.id))}>
                <span>{level.kind === 'amount' ? titleOf(level.origin) : ''}</span>
                <span className="tr-part-value">{level.kind === 'amount' ? amountOf(level.origin) : ''}</span>
              </button>
            </li>
          ))}
        </ol>
      )}
      {levels.slice(-1).map((level) => box(level, levels.length - 1))}
    </div>
  );
}
