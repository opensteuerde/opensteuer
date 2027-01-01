// A finished area is named once: its drawing with a stamp, what its answers brought, and how many areas are done.
// It lies above the page, takes no taps and goes by itself.

import { useEffect, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api } from '../api';
import { Areas } from '../charts/Areas';
import type { Area } from '../charts/model';
import { useCountUp } from '../components/useCountUp';
import { formatMoney } from '../money';
import { t } from '../texts';
import type { Result } from '../types';
import { GROUP_THINGS, Icon, Thing } from '../ui';
import { w } from './texts';

/** The amount of the area as on the receipt; none while the result is still open. */
function useBrought(id: number, group: string): string | null {
  const client = useQueryClient();
  const [amount, setAmount] = useState<string | null>(null);
  useEffect(() => {
    let gone = false;
    void (async () => {
      await client.refetchQueries({ queryKey: ['result', id] }, { cancelRefetch: false });
      const balance = client.getQueryData<Result>(['result', id])?.balance?.total;
      if (gone || !balance) return;
      const { parts } = await client.fetchQuery({ queryKey: ['earned', id, balance], queryFn: () => api.earned(id), retry: false, staleTime: Infinity });
      if (!gone) setAmount(parts.find((p) => p.group === group)?.amount ?? null);
    })().catch(() => undefined);
    return () => {
      gone = true;
    };
  }, [client, id, group]);
  return amount;
}

function Amount({ amount }: { amount: string }) {
  const counted = useCountUp(amount, true) ?? amount;
  return (
    <span className="area-done-amount">
      <span className="sr-only">{w.areaBrought(formatMoney(amount))}</span>
      <span aria-hidden="true">{w.areaBrought(formatMoney(counted))}</span>
    </span>
  );
}

export function AreaDone({ id, group, areas }: { id: number; group: string; areas: Area[] }) {
  const amount = useBrought(id, group);
  return (
    <div className="area-done" role="status" data-tab={group}>
      <span className="area-done-picture">
        <Thing name={GROUP_THINGS[group] ?? 'box'} />
        <Icon name="check" size={20} />
      </span>
      <span className="area-done-text">
        <strong>{w.areaDone(t.groupNames[group] ?? '')}</strong>
        {amount && <Amount amount={amount} />}
      </span>
      <Areas areas={areas} fresh={group} />
    </div>
  );
}
