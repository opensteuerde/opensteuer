import { Link } from 'react-router';
import { ActionBar, BackLink } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { buttonClass, Status } from '../ui';
import type { Holding } from './api';
import type { PageProps } from './CryptoPage';
import { ct } from './texts';

const f = ct.free;
/** Today in the time of the person, as in the files of the server. */
const today = () => new Date().toLocaleDateString('sv-SE');

/** Coins still held: first those to wait for, by the day from which selling them is free of tax. */
export function FreeFrom({ id, person, about, view, home }: PageProps) {
  const isFree = (lot: Holding) => lot.free_from !== null && lot.free_from <= today();
  const waiting = view.holdings.filter((lot) => !isFree(lot)).sort((a, b) => (a.free_from ?? '').localeCompare(b.free_from ?? ''));
  const parts = [
    { title: f.waiting, lots: waiting },
    { title: f.now, lots: view.holdings.filter(isFree) },
  ].filter((part) => part.lots.length > 0);
  const taken = Object.values(view.taking ?? {}).some((each) => each.done);
  return (
    <div className="step">
      <Heading title={f.title} about={about} intro={parts.length > 0 ? f.intro : f.none} group="money" />
      {taken && (
        <p role="status">
          <Status tone="done">{f.taken}</Status>
        </p>
      )}
      {parts.map(({ title, lots }) => (
        <section key={title} aria-label={title}>
          <h2 className="crypto-heading">{title}</h2>
          <ul className="ledger crypto-list">
            {lots.map((lot) => (
              <li key={`${lot.coin}/${lot.wallet}/${lot.acquired}`} className="row crypto-line">
                <div>
                  <strong>{f.coins(lot.quantity, lot.coin)}</strong>
                  <p className="crypto-soft">{f.bought(lot.acquired, lot.wallet)}</p>
                </div>
                {lots === waiting && <span className="crypto-outcome">{lot.free_from ? f.from(lot.free_from) : f.missing}</span>}
              </li>
            ))}
          </ul>
        </section>
      ))}
      {parts.length > 0 && view.last_day && <p className="crypto-soft">{f.asOf(view.last_day)}</p>}
      <ActionBar>
        <div className="action-row">
          <BackLink to={`/fall/${id}/krypto/${person}?schritt=ergebnis`} />
          <Link to={home} className={buttonClass('primary', 'primary')}>
            {f.done}
          </Link>
        </div>
      </ActionBar>
    </div>
  );
}
