import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { buttonClass, Thing } from '../ui';
import { cryptoApi } from './api';
import { ct } from './texts';

export const cryptoKey = (id: number, person: string) => ['crypto', id, person];
export const useCrypto = (id: number, person: string) => useQuery({ queryKey: cryptoKey(id, person), queryFn: () => cryptoApi.view(id, person) });

/** The way from the question about private sales to the pages about crypto. */
export function CryptoEntry({ id, person }: { id: number; person: string }) {
  const known = useCrypto(id, person).data?.files.length;
  return (
    <section className="card upload crypto-entry" aria-labelledby="crypto-title">
      <Thing name="coins" />
      <div>
        <h2 id="crypto-title">{ct.entry.title}</h2>
        <p>{ct.entry.text}</p>
      </div>
      <Link to={`/fall/${id}/krypto/${person}`} className={buttonClass('secondary', 'upload-button')}>
        {known ? ct.entry.done : ct.entry.open}
      </Link>
    </section>
  );
}
