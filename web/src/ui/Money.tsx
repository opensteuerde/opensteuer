import { absMoney, formatMoney, signOf } from '../money';

interface Props {
  /** Exact amount as a string. For a balance, negative means refund. */
  amount: string;
  /** `balance` shows the absolute value and colours a refund; a back payment keeps the text colour. */
  kind?: 'amount' | 'balance';
  size?: 'ui' | 'figure';
  className?: string;
}

export function Money({ amount, kind = 'amount', size = 'ui', className = '' }: Props) {
  const refund = kind === 'balance' && signOf(amount) < 0;
  return (
    <span className={`ui-money ui-money--${size}${refund ? ' ui-money--positive' : ''}${className ? ` ${className}` : ''}`}>
      {formatMoney(kind === 'balance' ? absMoney(amount) : amount)}
    </span>
  );
}
