import { useQuery } from '@tanstack/react-query';
import { useState } from 'react';
import { Link, useParams, useSearchParams } from 'react-router';
import { ApiError, api } from '../api';
import { useExplain } from '../explain/context';
import { termOfNode } from '../explain/match';
import { ExplainButton, Terms } from '../explain/Terms';
import { Failed } from '../components/Failed';
import { PageWaiting } from '../components/PageWaiting';
import { Refusals } from '../components/Refusals';
import { formValue } from '../form';
import { useAssessment, useCatalogue, useFacts } from '../hooks';
import { absMoney, formatMoney, signOf } from '../money';
import { planSteps } from '../plan';
import { labelOf, questionLink, questionOfKey } from '../questions';
import { useHelpAbout } from '../shell/help';
import { t } from '../texts';
import type { DerivationStep, Entity } from '../types';
import { Fold, Icon, Status } from '../ui';
import { caseOf, isMissing } from '../useCase';
import { findStep, MAIN, trailTo, valueText, whyLink } from '../why';

const usable = (step: DerivationStep | undefined): boolean => step !== undefined && (step.status === 'complete' || step.status === 'placeholder');

/** Of a long way only the end is shown; the rest opens with a tap. */
const TRAIL_END = 2;

/** Steps that add nothing to this case: they stay reachable, but folded away. */
const isNothing = (step: DerivationStep) => step.value === false || (typeof step.value === 'string' && /^-?\d+\.\d{2}$/.test(step.value) && signOf(step.value) === 0);

export function WhyPage() {
  const id = Number(useParams().id);
  const node = useParams().node ?? '';
  const [params] = useSearchParams();
  const entity = params.get('entity');
  const context = params.get('context') ?? MAIN;
  const assessment = useAssessment(id);
  const catalogue = useCatalogue(assessment.data?.year);
  const facts = useFacts(id);
  const balance = useQuery({ queryKey: ['why', id, 'balance', null, MAIN], queryFn: () => api.derivation(id, 'balance', null), retry: false });
  const derivation = useQuery({ queryKey: ['why', id, node, entity, context], queryFn: () => api.derivation(id, node, entity, context), retry: false });
  const [whole, setWhole] = useState(false);
  useHelpAbout({ node });
  const term = termOfNode(useExplain().terms, node);
  if (derivation.isError) {
    const unknown = derivation.error instanceof ApiError && derivation.error.status === 404;
    return unknown && !isMissing(assessment.error) ? <p className="page muted">{t.why.notFound}</p> : <Failed missing={isMissing(assessment.error)} />;
  }
  if (assessment.isError || catalogue.isError || facts.isError) return <Failed missing={isMissing(assessment.error)} />;
  if (!derivation.data || !assessment.data || !catalogue.data || !facts.data) return <PageWaiting />;

  const entities = assessment.data.entities;
  const joint = assessment.data.filing === 'joint';
  const c = caseOf(catalogue.data, assessment.data, facts.data, undefined);
  const steps = derivation.data.steps;
  const step = findStep(steps, node, entity, context);
  if (!step) return <p className="page muted">{t.why.notFound}</p>;
  const nameOf = (entityId: string | null): string | null => {
    const found: Entity | undefined = entities.find((e) => e.id === entityId);
    // With one person on the return the name says nothing new.
    return found && (joint || found.kind !== 'taxpayer') ? labelOf(found, entities) : null;
  };
  const title = (s: { label: string | null; node: string; entity: string | null }) => {
    const who = nameOf(s.entity);
    return `${s.label ?? s.node}${who ? `, ${who}` : ''}`;
  };
  const askedAbout = (key: string) => questionOfKey(catalogue.data.questions, key, entities, joint);
  const storedOf = (key: string) => facts.data.find((f) => f.key === key)?.current ?? null;

  const inputs = step.inputs.map((input) => ({ input, source: findStep(steps, input.node, input.entity, input.context) }));
  const counting = inputs.filter(({ source }) => !source || !isNothing(source));
  const nothing = inputs.filter(({ source }) => source && isNothing(source));
  const given = step.facts.filter((fact) => fact.origin !== 'default' || storedOf(fact.key) !== null);
  const unanswered = step.facts.filter((fact) => !given.includes(fact));
  const parts = usable(step) && step.value !== null && typeof step.value === 'object' ? Object.entries(step.value) : null;
  const headline = parts ? (step.value as Record<string, unknown>).total : step.value;
  // The balance carries a sign in the data; in words it is a refund or a back payment.
  const isBalance = node === 'balance' && usable(step) && typeof headline === 'string' && signOf(headline) !== 0;
  const shownTitle = isBalance ? (signOf(headline) < 0 ? t.result.refund : t.result.payment) : title(step);
  const trail = trailTo(balance.data?.steps ?? [], node, entity, context);
  const folded = !whole && trail.length > TRAIL_END + 1;

  const inputRow = ({ input, source }: (typeof inputs)[number]) => (
    <li key={`${input.node}/${input.entity}/${input.context}`}>
      <Link to={whyLink(id, input.node, input.entity, input.context)}>
        <span>{source ? title(source) : input.node}</span>
        {source && usable(source) && <span className="number">{valueText(source.value)}</span>}
        <Icon name="next" />
      </Link>
    </li>
  );

  return (
    <div className="page why">
      <nav aria-label={t.why.trail} className="trail">
        <ol>
          <li>
            <Link to={`/fall/${id}/los?s=summary`}>{t.why.back}</Link>
          </li>
          {folded && (
            <li>
              <button type="button" className="trail-more" aria-label={t.why.trailMore} onClick={() => setWhole(true)}>
                …
              </button>
            </li>
          )}
          {(folded ? trail.slice(-TRAIL_END) : trail).map((s) => (
            <li key={`${s.node}/${s.entity}/${s.context}`}>
              <Link to={whyLink(id, s.node, s.entity, s.context)}>{title(s)}</Link>
            </li>
          ))}
        </ol>
      </nav>
      <div className="why-columns">
        <div className="why-main">
          <header>
            <h1 className="question">{shownTitle}</h1>
            {usable(step) && typeof headline === 'string' && <p className={`why-value${isBalance && signOf(headline) < 0 ? ' why-value--refund' : ''}`}>{valueText(isBalance ? absMoney(headline) : headline)}</p>}
            {usable(step) && !parts && typeof headline !== 'string' && <p className="why-value">{valueText(step.value)}</p>}
            <p className="why-text"><Terms text={step.explanation ?? t.why.noExplanation} own={term?.id} /></p>
            {context !== MAIN && <p className="why-text muted">{context.endsWith('surcharge') ? t.why.surcharge : t.why.variant}</p>}
            {term && (
              <p className="meta">
                <ExplainButton term={term} />
              </p>
            )}
            {step.citation && (
              <p className="meta">
                {t.why.citation}: {step.citation}
              </p>
            )}
          </header>
          {!usable(step) && (
            <div className="notice" role="note">
              {step.refusal ? <Refusals id={id} refusals={[step.refusal]} case={c} steps={planSteps(c)} /> : <p>{t.why.notReady}</p>}
              {step.missing.length > 0 && (
                <>
                  <p>{t.why.notReadyOpen}</p>
                  <ul>
                    {step.missing.map((key) => {
                      const q = askedAbout(key);
                      return <li key={key}>{q ? <Link to={questionLink(id, q)}>{q.text?.question ?? key}</Link> : key}</li>;
                    })}
                  </ul>
                </>
              )}
            </div>
          )}
          {parts && parts.length > 1 && (
            <section aria-label={t.why.partsTitle}>
              <h2>{t.why.partsTitle}</h2>
              <ul className="chain">
                {parts
                  .filter(([part]) => part !== 'total')
                  .map(([part, value]) => (
                    <li key={part}>
                      <span className="chain-plain">
                        <span>{t.why.parts[part] ?? part}</span>
                        <span className="number">{valueText(value as DerivationStep['value'])}</span>
                      </span>
                    </li>
                  ))}
              </ul>
            </section>
          )}
          {inputs.length > 0 && (
            <section aria-labelledby="why-inputs">
              <h2 id="why-inputs">{t.why.inputs}</h2>
              {counting.length > 0 && <ul className="chain">{counting.map(inputRow)}</ul>}
              {nothing.length > 0 && (
                <Fold label={t.why.nothing(nothing.length)}>
                  <ul className="chain">{nothing.map(inputRow)}</ul>
                </Fold>
              )}
            </section>
          )}
          {step.facts.length > 0 && (
            <section aria-labelledby="why-facts">
              <h2 id="why-facts">{t.why.facts}</h2>
              <ul className="chain">
                {given.map((fact) => {
                  const q = askedAbout(fact.key);
                  const stored = storedOf(fact.key);
                  const amount = q && stored ? (q.type === 'amount' ? formatMoney(String(stored.value)) : formValue(q, stored.value).shown) : null;
                  const inner = (
                    <>
                      <span>
                        {q?.text?.label ?? fact.key}
                        <span className="meta">{t.why.origins[fact.origin] ?? fact.origin}</span>
                      </span>
                      {amount && <span className="number">{amount}</span>}
                    </>
                  );
                  return (
                    <li key={fact.key}>
                      {q ? (
                        <Link to={questionLink(id, q)}>
                          {inner}
                          <Icon name="next" />
                        </Link>
                      ) : (
                        <span className="chain-plain">{inner}</span>
                      )}
                    </li>
                  );
                })}
              </ul>
              {unanswered.length > 0 && (
                <Fold label={t.why.unanswered(unanswered.length)}>
                  <ul className="chain">
                    {unanswered.map((fact) => {
                      const q = askedAbout(fact.key);
                      return (
                        <li key={fact.key}>
                          {q ? (
                            <Link to={questionLink(id, q)}>
                              <span>{q.text?.label}</span>
                              <Icon name="next" />
                            </Link>
                          ) : (
                            <span className="chain-plain">{fact.key}</span>
                          )}
                        </li>
                      );
                    })}
                  </ul>
                </Fold>
              )}
            </section>
          )}
        </div>
        {step.parameters.length > 0 && (
          <aside className="why-side" aria-labelledby="why-law">
            <h2 id="why-law">{t.why.parameters}</h2>
            <dl className="law">
              {step.parameters.map((p) => (
                <div key={p.key}>
                  <dt>{p.citation ?? p.key}</dt>
                  <dd>
                    {p.text ?? t.why.table}
                    {!p.checked && <Status tone="missing">{t.why.unchecked}</Status>}
                  </dd>
                </div>
              ))}
            </dl>
          </aside>
        )}
      </div>
    </div>
  );
}
