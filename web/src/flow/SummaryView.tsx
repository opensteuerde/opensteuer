import { Link } from 'react-router';
import { Disclaimer } from '../disclaimer/Disclaimer';
import { Refusals } from '../components/Refusals';
import { onlyEntries } from '../refusals';
import { buttonClass, Icon, TopicIcon } from '../ui';
import { ActionBar, BackLink } from './ActionBar';
import { filingLink } from '../filing/parts';
import { f } from '../filing/texts';
import { Heading } from './Heading';
import { blockingSteps, type Step } from '../plan';
import { SavingsNote } from '../savings/Teaser';
import { absMoney, formatMoney, signOf } from '../money';
import { t } from '../texts';
import { Hands } from '../voice/Hands';
import { ending } from '../voice/script';
import type { LoadedCase } from '../useCase';
import { stepName, stepPath } from './names';
import { Statement } from './Statement';
import { Receipt } from '../rewards/Receipt';
import { useReveal } from '../rewards/reveal';

export function SummaryView({ id, loaded, back }: { id: number; loaded: LoadedCase; back: string }) {
  const { case: c, steps, status, result } = loaded;
  const blocking = blockingSteps(c, steps);
  const blocked = status.refusals.length > 0 || result?.status === 'unsupported';
  const ready = !blocked && blocking.length === 0 && (result?.status === 'complete' || result?.status === 'placeholder');
  const conflict = blocked && onlyEntries(status.refusals);
  const title = conflict ? t.summary.conflict : blocked ? t.summary.unsupported : ready ? t.summary.ready : t.summary.open;
  const first: Step | undefined = blocking[0];
  const total = result?.balance?.total ?? null;
  const reveal = useReveal(id, ready ? total : null);
  const said = ending({ blocked, open: blocking.map(stepName), sign: total === null ? 0 : signOf(total), amount: total === null ? null : formatMoney(absMoney(total)), preliminary: result?.status === 'placeholder' });
  return (
    <div className="step">
      <Heading title={title} intro={ready ? null : conflict ? t.summary.conflictIntro : blocked ? t.group.unsupportedText : t.summary.openIntro} />
      <Hands text={said} />
      {!blocked && blocking.length > 0 && (
        <section aria-labelledby="open-title">
          <h2 id="open-title" className="sr-only">
            {t.summary.openTitle}
          </h2>
          <ul className="card open-list">
            {blocking.map((s) => (
              <li key={s.id} data-tab={'group' in s ? s.group : undefined}>
                <Link to={stepPath(id, s)}>
                  <TopicIcon group={'group' in s ? s.group : undefined} />
                  <span>
                    {stepName(s)}
                    {s.kind === 'fields' && s.about ? `, ${s.about}` : ''}
                  </span>
                  <Icon name="next" size={20} />
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
      {status.refusals.length > 0 && (
        <div className="card">
          <Refusals id={id} refusals={status.refusals} case={c} steps={steps} />
        </div>
      )}
      <Statement id={id} loaded={loaded} reveal={reveal}>
        {ready && total !== null && <Receipt id={id} c={c} balance={total} reveal={reveal} />}
      </Statement>
      {ready && (
        <section aria-labelledby="after-title" className="card after">
          <div>
            <h2 id="after-title">{t.summary.afterTitle}</h2>
            <p>{t.summary.afterText}</p>
          </div>
          <Link to={filingLink(id)} className={buttonClass('primary')}>
            {f.link}
          </Link>
        </section>
      )}
      {result?.balance && <Disclaimer />}
      {ready && <SavingsNote c={c} steps={steps} />}
      <ActionBar>
        <div className="action-row">
          <BackLink to={back} />
          {first && !blocked ? (
            <Link to={stepPath(id, first)} className={buttonClass('primary', 'primary')}>
              {t.step.nextTo(stepName(first))}
            </Link>
          ) : (
            <Link to="/uebersicht" className={buttonClass(ready ? 'secondary' : 'primary', 'primary')}>
              {t.summary.toOverview}
            </Link>
          )}
        </div>
      </ActionBar>
    </div>
  );
}
