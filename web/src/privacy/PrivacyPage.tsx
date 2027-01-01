/** `/datenschutz-erklaert`: what stays, what may leave and when, and how anybody can check it. The facts: docs/PRIVACY.md. */
import { useQuery } from '@tanstack/react-query';
import { useEffect } from 'react';
import { Link } from 'react-router';
import { fetchStatus } from '../assistant/api';
import { DEVICE_PATH } from '../edition';
import { buttonClass, Icon, Points } from '../ui';
import { Kept, OpenSwitch } from './Drawing';
import { useEditionName } from './edition';
import { pt } from './texts';
import './privacy.css';

export function PrivacyPage({ source = __PROJECT__.source }: { source?: string }) {
  const edition = useEditionName();
  // Only a host that brings an AI for invited people names one.
  const operator = useQuery({ queryKey: ['assistant'], queryFn: fetchStatus, retry: false }).data?.included?.operator;
  useEffect(() => {
    document.title = `${pt.title} | opensteuer`;
  }, []);
  const device = edition !== 'server';
  return (
    <div className="page pv">
      <header>
        <h1 className="question">{pt.title}</h1>
        <p className="db-lead">{pt.lead}</p>
      </header>
      <div className="pv-map">
        <section className="pv-stays" data-tab="about" aria-labelledby="stays">
          <h2 id="stays">{pt.map.stays[edition]}</h2>
          <Points items={[...pt.map.items, pt.map.receipts]} />
          <Kept edition={edition} />
        </section>
        <section className="pv-leaves" aria-labelledby="leaves">
          <h2 id="leaves">{pt.map.leaves}</h2>
          <p>{pt.map.off}</p>
          <ul>
            {pt.exits(edition, operator).map((exit) => (
              <li key={exit.when}>
                <OpenSwitch />
                <div className="card">
                  <strong>
                    <Icon name={exit.icon} size={20} />
                    {exit.when}
                  </strong>
                  <dl>
                    <dt>{pt.map.what}</dt>
                    <dd>{exit.what}</dd>
                    <dt>{pt.map.to}</dt>
                    <dd>{exit.to}</dd>
                  </dl>
                </div>
              </li>
            ))}
          </ul>
          <p>{pt.sensitive}</p>
        </section>
      </div>
      <div className="pv-more">
        <section aria-labelledby="place">
          <h2 id="place">{pt.place.title}</h2>
          {pt.place[edition].map((line) => (
            <p key={line}>{line}</p>
          ))}
          {pt.loads[edition] && <p>{pt.loads[edition]}</p>}
        </section>
        <section aria-labelledby="backup">
          <h2 id="backup">{pt.backup.title}</h2>
          <p>{device ? pt.backup.device : pt.backup.server}</p>
          <Link to={device ? DEVICE_PATH : '/uebersicht'} className={buttonClass('secondary')}>
            {device ? pt.backup.toDevice : pt.backup.toOverview}
          </Link>
        </section>
        <section aria-labelledby="check">
          <h2 id="check">{pt.check.title}</h2>
          <Points items={[...pt.check[edition], ...(source ? [pt.check.source] : [])]} />
          {source && (
            <a href={source} target="_blank" rel="noreferrer" className={buttonClass('secondary')}>
              {pt.check.toSource}
            </a>
          )}
        </section>
      </div>
    </div>
  );
}
