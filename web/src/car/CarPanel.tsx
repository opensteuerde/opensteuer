// What the answers about the company car bring: an amount when the employer's figures are there, else a tip.

import type { ReactNode } from 'react';
import { formatMoney, signOf } from '../money';
import { Button } from '../ui';
import type { CarView } from './api';
import type { CarTip } from './rules';
import { ct } from './texts';
import './car.css';

const text = ct.result;

interface Props {
  says: CarTip | 'result';
  view: CarView | undefined;
  settled: boolean;
  failed: boolean;
  /** The days are asked on this step, and none is chosen yet. */
  waits: boolean;
  disabled: boolean;
  /** Stores the answers and shows the calculation for the tax office. */
  onProof: () => void;
}

export function CarPanel({ says, view, settled, failed, waits, disabled, onProof }: Props) {
  if (says !== 'result') {
    return (
      <aside className="car-panel">
        <strong>{ct.tips[says].title}</strong>
        <p>{ct.tips[says].text}</p>
      </aside>
    );
  }
  return (
    <div role="status" aria-busy={!settled}>
      {failed ? <p className="ui-field-error">{text.failed}</p> : view ? <Outcome view={view} settled={settled} waits={waits} disabled={disabled} onProof={onProof} /> : <p className="meta">{text.busy}</p>}
    </div>
  );
}

function Outcome({ view, settled, waits, disabled, onProof }: Pick<Props, 'settled' | 'waits' | 'disabled' | 'onProof'> & { view: CarView }) {
  const panel = (kind: string, content: ReactNode) => (
    <div className={`car-panel${kind}`} data-old={!settled || undefined}>
      {content}
    </div>
  );
  if (view.refusal) {
    return panel(
      ' car-panel--wrong',
      <>
        <strong>{view.refusal.title}</strong>
        <p>
          {view.refusal.text} {view.refusal.action}
        </p>
      </>,
    );
  }
  const byTrips = view.lines.filter((line) => line.trips !== null);
  if (view.reduction === null || (waits && signOf(view.reduction) === 0)) {
    return panel('', <p>{waits ? text.open : text.openPaid}</p>);
  }
  if (signOf(view.reduction) === 0) {
    return panel(
      '',
      <>
        <strong>{text.nothing}</strong>
        <p>{text.nothingText}</p>
      </>,
    );
  }
  const trips = byTrips.reduce((sum, line) => sum + (line.trips ?? 0), 0);
  const taxed = byTrips.reduce((sum, line) => sum + (line.last - line.first + 1) * Number(view.rates.trips_per_month), 0);
  const saves = view.saving !== null && signOf(view.saving) > 0;
  return panel(
    ' car-panel--saves',
    <>
      {saves && (
        <p className="car-saves">
          {text.saves} <strong>{formatMoney(view.saving as string)}</strong>
        </p>
      )}
      <p>
        {text.wage(formatMoney(view.reduction))} {byTrips.length > 0 && text.trips(trips, taxed)} {view.saving === null ? text.later : saves ? '' : text.noTax}
      </p>
      <p>{text.commute}</p>
      <Button disabled={disabled || !settled} onClick={onProof}>
        {text.proof}
      </Button>
    </>,
  );
}
