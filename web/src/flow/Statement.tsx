// The result and the way to it: the figure on a dark sheet, below it five lines that unfold into their parts.

import { useQuery } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { Link } from 'react-router';
import { api } from '../api';
import { Balance } from '../charts/Balance';
import { ResultBar } from '../components/ResultBar';
import { formatMoney, signOf } from '../money';
import { t } from '../texts';
import type { LoadedCase } from '../useCase';
import { Fold, Icon } from '../ui';
import { MAIN, whyLink } from '../why';
import { statementOf, type LineId, type StatementLine } from './statement';

interface Props {
  id: number;
  loaded: LoadedCase;
  reveal?: boolean;
  /** Nothing is missing: what to do with the result. It stands on the same sheet. */
  onward?: ReactNode;
  /** Between the amount and the way to it. */
  children?: ReactNode;
}

function Line({ id, line }: { id: number; line: StatementLine }) {
  const { amount } = line;
  if (amount === null) return null;
  const minus = (line.id === 'deductions' || line.id === 'paid') && signOf(amount) > 0;
  const row = (
    <>
      <span>{t.statement.lines[line.id]}</span>
      <span className="number">
        {minus ? '− ' : ''}
        {formatMoney(amount)}
      </span>
    </>
  );
  if (line.parts.length === 0) {
    return (
      <Link className={`statement-line statement-line--${line.id}`} to={whyLink(id, line.node, null)}>
        {row}
        <Icon name="next" />
      </Link>
    );
  }
  return (
    <Fold inside className={`statement-parts statement-line--${line.id}`} label={t.statement.lines[line.id]} value={`${minus ? '− ' : ''}${formatMoney(amount)}`}>
      <ul>
        {line.parts.map((part) => (
          <li key={`${part.node}/${part.entity}`}>
            <Link to={whyLink(id, part.node, part.entity)}>{part.label}</Link>
            <span className="number">{formatMoney(part.amount)}</span>
          </li>
        ))}
      </ul>
    </Fold>
  );
}

export function Statement({ id, loaded, reveal, onward, children }: Props) {
  const { result, resultError, status, case: c } = loaded;
  const derivation = useQuery({ queryKey: ['why', id, 'balance', null, MAIN], queryFn: () => api.derivation(id, 'balance', null), retry: false });
  const shows = result && !resultError && result.status !== 'incomplete' && result.status !== 'unsupported' && !status.certificateMissing && status.refusals.length === 0;
  if (!shows) return null;
  const lines = statementOf(derivation.data?.steps, c.assessment.entities, result.balance?.total ?? null);
  const total = result.balance?.total ?? null;
  const amountOf = (line: LineId) => lines.find((l) => l.id === line)?.amount;
  const [tax, paid] = [amountOf('tax'), amountOf('paid')];
  const tone = !onward || total === null ? '' : signOf(total) < 0 ? ' sheet--result' : ' sheet--calm';
  return (
    <section className="statement" aria-label={t.statement.title}>
      <div className={`sheet${tone}${reveal ? ' sheet--reveal' : ''}`}>
        <ResultBar id={id} result={result} error={resultError} {...status} size="large" reveal={reveal} />
        {onward}
      </div>
      {onward && tax && paid && <Balance tax={tax} paid={paid} reveal={reveal} />}
      {children}
      {derivation.data && (
        <div className="card statement-lines">
          {lines.map((line) => (
            <Line key={line.id} id={id} line={line} />
          ))}
        </div>
      )}
    </section>
  );
}
