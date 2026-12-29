import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { ApiError } from '../api';
import { absMoney, formatMoney, fromCents, signOf, toCents } from '../money';
import { stepPath } from '../flow/names';
import { feel } from '../haptics';
import { useCountUp } from './useCountUp';
import { onlyEntries } from '../refusals';
import { t } from '../texts';
import type { Refusal, Result } from '../types';
import { Money, Status } from '../ui';
import { whyLink } from '../why';

interface Props {
  id: number;
  result: Result | undefined;
  error: unknown;
  /** Steps that still keep the result from being final. */
  open?: number;
  /** Figures of the employer's certificate are still unanswered: no amount is shown at all. */
  certificateMissing?: boolean;
  /** Why the case is not computed; the large bar has the reasons next to it, the small one leads to them. */
  refusals?: Refusal[];
  size?: 'compact' | 'large';
  /** False while the result still belongs to the answers before the last one. */
  settled?: boolean;
  /** The amount is shown for the first time and counts up from zero. */
  reveal?: boolean;
}

interface Change {
  key: number;
  text: string;
  better: boolean;
}

/**
 * Watches the balance and reports when an answer moved it. Only real changes between two calculated
 * results count; the first value after loading and any state without a balance report nothing.
 */
function useChange(total: string | null): Change | null {
  const previous = useRef<string | null>(null);
  const [change, setChange] = useState<Change | null>(null);
  useEffect(() => {
    const before = previous.current;
    previous.current = total;
    if (before === null || total === null || before === total) return;
    const delta = toCents(total) - toCents(before);
    const better = delta < 0n;
    const amount = formatMoney(fromCents(better ? -delta : delta));
    setChange({ key: Date.now(), text: better ? t.result.better(amount) : t.result.worse(amount), better });
  }, [total]);
  return change;
}

export function ResultBar({ id, result, error, open = 0, certificateMissing = false, refusals = [], size = 'compact', settled = true, reveal = false }: Props) {
  const blocked = refusals.length > 0 || result?.status === 'unsupported';
  // Right after an answer the result still belongs to the answers before it: the last amount stays until it is there.
  const known = result && !error && !blocked && result.status !== 'incomplete' && !certificateMissing ? (result.balance?.total ?? null) : null;
  const held = useRef(known);
  if (settled) held.current = known;
  const total = blocked || error ? null : held.current;
  const change = useChange(total);
  const counted = useCountUp(total, reveal) ?? total;
  // More for the person can be felt; less is only said.
  const gained = size === 'compact' && change?.better ? change.key : null;
  useEffect(() => {
    if (gained !== null) feel('gain');
  }, [gained]);
  let body;
  if (blocked) {
    const note = <strong>{onlyEntries(refusals) ? (size === 'compact' ? t.result.checkShort : t.result.checkEntries) : size === 'compact' ? t.result.whyNone : t.result.notCalculable}</strong>;
    body = <span className="result-note">{size === 'compact' ? <Link to={stepPath(id, 'summary')}>{note}</Link> : note}</span>;
  } else if (error) {
    body = <span className="result-note">{error instanceof ApiError && error.status === 409 ? t.result.needPeople : t.result.unavailable}</span>;
  } else if (!result) {
    body = <span className="result-note">{t.loading}</span>;
  } else if (total === null) {
    body = (
      <>
        <span className="result-label">{t.result.none}</span>
        {size === 'large' && <span className="result-note">{certificateMissing ? t.result.certificateMissing : open > 0 ? t.result.open(open) : t.result.unavailable}</span>}
      </>
    );
  } else {
    const sign = signOf(total);
    const label = sign === 0 ? t.result.zero : sign < 0 ? t.result.refund : t.result.payment;
    // The slim header has room for one word; the full label stays in the accessible text.
    const shown = size === 'compact' && sign !== 0 ? (sign < 0 ? t.result.refundShort : t.result.paymentShort) : label;
    const badge = open > 0 ? t.result.interim : result.status === 'placeholder' ? t.result.preliminaryShort : null;
    body = (
      <>
        <span className="result-label" aria-hidden="true">
          {size === 'compact' && open > 0 ? t.result.soFar(shown) : shown}
        </span>
        <span className="result-amount">
          <span className="sr-only">
            {label}
            {sign !== 0 && ` ${formatMoney(absMoney(total))}`}
            {open > 0 ? ` (${t.result.interim})` : result.status === 'placeholder' && ` (${t.result.preliminary})`}
          </span>
          {sign !== 0 && (
            <span aria-hidden="true">
              <Money amount={counted ?? total} kind="balance" size={size === 'large' ? 'figure' : 'ui'} />
            </span>
          )}
        </span>
        {badge && (
          <span className="result-badge" aria-hidden="true">
            <Status tone="missing">{badge}</Status>
          </span>
        )}
        {change && (
          <span key={change.key} className={`delta${change.better ? ' delta--better' : ''}`} aria-hidden="true">
            {change.text}
          </span>
        )}
        {size === 'large' && (
          <Link to={whyLink(id, 'balance', null)} className="result-why">
            {t.result.why}
          </Link>
        )}
      </>
    );
  }
  return (
    <div role="status" className={`result result--${size}`} aria-label={t.result.label}>
      {body}
    </div>
  );
}
