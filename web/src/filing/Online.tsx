/** The guide for Mein ELSTER. Only what the official pages show is named; the rest is described in words. */
import { Disclaimer } from '../disclaimer/Disclaimer';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { LineHelp, LineRow, textOf, titleOf } from '../forms/OfficialForms';
import { useFormTicks } from '../hooks';
import { t } from '../texts';
import type { Assessment, OfficialForm } from '../types';
import { buttonClass, ChoiceGroup, Fold, Icon } from '../ui';
import { useAccountAnswer } from './api';
import { Documents, filingLink, FormNames, KeepReady, Next, Official, outcome, Screen } from './parts';
import { ReviewNote } from './Review';
import { SentForm } from './SentForm';
import { f } from './texts';
import type { Filing } from './types';

const PORTAL = 'https://www.elster.de/eportal/start';
const REGISTER = 'https://www.elster.de/eportal/registrierung-auswahl';
/** Forms of their own in Mein ELSTER, sent one by one. */
const SEPARATE = new Set(['cash', 'farm_average']);
const kindOf = (form: OfficialForm) => form.id.split(':')[0]!;

export const ONLINE_STEPS = ['konto', 'formular', 'werte', 'senden'] as const;
const at = (step: (typeof ONLINE_STEPS)[number]) => {
  const progress = { at: ONLINE_STEPS.indexOf(step) + 1, of: ONLINE_STEPS.length };
  return { count: f.steps(progress.at, progress.of), progress };
};

const toEnter = (form: OfficialForm) => form.lines.filter((line) => textOf(line) !== null);

/** Lines ticked and lines to enter, in one form or in all. A tick counts as long as the value is the same. */
export function enteredOf(assessment: Assessment, forms: OfficialForm[]): { done: number; all: number } {
  const lines = forms.flatMap(toEnter);
  return { done: lines.filter((line) => assessment.interview.form_done?.[line.id] === textOf(line)).length, all: lines.length };
}

export function Account({ assessment }: { assessment: Assessment }) {
  const answer = useAccountAnswer(assessment);
  const has = assessment.interview.elster_account;
  return (
    <Screen title={f.account.title} {...at('konto')} lead={f.account.text} thing="keys">
      <ChoiceGroup<boolean>
        label={f.account.title}
        options={[
          { value: true, label: f.account.yes },
          { value: false, label: f.account.no },
        ]}
        selected={has === undefined ? [] : [has]}
        onToggle={answer}
      />
      {has === false && (
        <section className="filing-account">
          <h2>{f.account.how}</h2>
          <ul className="card filing-names">
            <li>
              <span>
                <strong>{f.account.fast}</strong>
                <span className="meta">{f.account.fastText}</span>
              </span>
            </li>
            <li>
              <span>
                <strong>{f.account.letter}</strong>
                <span className="meta">{f.account.letterText}</span>
              </span>
            </li>
          </ul>
          <p>{f.account.need}</p>
          <Official href={REGISTER} primary>
            {f.account.link}
          </Official>
        </section>
      )}
      <Next back={filingLink(assessment.id)}>
        {has !== undefined && (
          <Link to={filingLink(assessment.id, 'formular')} className={buttonClass(has ? 'primary' : 'secondary')}>
            {has ? f.next : f.account.done}
          </Link>
        )}
      </Next>
    </Screen>
  );
}

export function OpenForm({ id, filing, forms }: { id: number; filing: Filing; forms: OfficialForm[] }) {
  const main = forms.some((form) => kindOf(form) === 'est1c') ? f.form.nonResident : f.form.resident;
  return (
    <Screen title={f.form.title} {...at('formular')} thing="laptop">
      <ol className="filing-steps">
        <li>
          <p>{f.form.login}</p>
          <Official href={PORTAL}>{f.form.link}</Official>
        </li>
        <li>{f.form.menu}</li>
        <li>
          {f.form.pick} <strong>{main}</strong>
        </li>
        <li>{f.form.year(filing.year)}</li>
      </ol>
      <FormNames title={f.form.annexes} forms={forms.filter((form) => !SEPARATE.has(kindOf(form)) && !kindOf(form).startsWith('est1'))} />
      {forms.some((form) => SEPARATE.has(kindOf(form))) && (
        <div className="filing-group">
          <FormNames title={f.form.separate} forms={forms.filter((form) => SEPARATE.has(kindOf(form)))} />
          <p className="muted">{f.form.separateText}</p>
        </div>
      )}
      <Next back={filingLink(id, 'konto')}>
        <Link to={filingLink(id, 'werte')} className={buttonClass('primary')}>
          {f.next}
        </Link>
      </Next>
    </Screen>
  );
}

/** One form at a time, line by line, beside the open portal. */
export function Values({ assessment, forms }: { assessment: Assessment; forms: OfficialForm[] }) {
  const { tick, failed } = useFormTicks(assessment.id);
  const [params] = useSearchParams();
  const entered = assessment.interview.form_done ?? {};
  const isDone = (form: OfficialForm) => enteredOf(assessment, [form]).done === toEnter(form).length;
  const first = forms.findIndex((form) => !isDone(form));
  // Where one left off; the place is kept while ticking, so the page never turns by itself.
  const [start] = useState(first < 0 ? 0 : first);
  const asked = Number(params.get('f')) - 1;
  const here = forms[asked] ? asked : start;
  const form = forms[here];
  const link = (n: number) => `${filingLink(assessment.id, 'werte')}&f=${n + 1}`;
  if (!form) return null;
  const next = forms[here + 1];
  const { done, all } = enteredOf(assessment, [form]);
  const list = (
    <nav aria-label={f.values.pick}>
      <ol className="filing-forms">
        {forms.map((other, n) => (
          <li key={other.id}>
            <Link to={link(n)} aria-current={n === here ? 'step' : undefined}>
              <span className="filing-forms-mark">{isDone(other) ? <Icon name="check" size={20} /> : n + 1}</span>
              <span>
                {titleOf(other)}
                <span className="filing-forms-count">{f.values.entered(enteredOf(assessment, [other]).done, toEnter(other).length)}</span>
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  );
  return (
    <Screen title={titleOf(form)} {...at('werte')} count={`${at('werte').count} · ${f.values.count(here + 1, forms.length)}`} aside={forms.length > 1 && list}>
      {forms.length > 1 && (
        <Fold key={form.id} className="filing-forms-more" label={f.values.pick}>
          {list}
        </Fold>
      )}
      <section aria-label={titleOf(form)} className="form-annexes">
        <div className="filing-entered">
          <p>{f.values.entered(done, all)}</p>
          <progress value={done} max={all || 1} aria-hidden="true" />
        </div>
        {kindOf(form).startsWith('est1') && (
          <div className="filing-own">
            <h2>{f.values.own}</h2>
            <ul>
              {f.values.ownItems.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}
        <ul className="line-rows">
          {form.lines.map((line) => (
            <LineRow key={line.id} line={line} entered={entered[line.id]} onTick={(value) => tick(line.id, value)} />
          ))}
        </ul>
        <LineHelp lines={form.lines} />
      </section>
      {failed && (
        <p className="alert form-failed" role="alert">
          {t.form.tickFailed}
        </p>
      )}
      <Next back={here > 0 ? link(here - 1) : filingLink(assessment.id, 'formular')}>
        <Link to={next ? link(here + 1) : filingLink(assessment.id, 'senden')} className={buttonClass('primary')}>
          {next ? f.values.next(titleOf(next)) : f.values.done}
        </Link>
      </Next>
    </Screen>
  );
}

export function CheckAndSend({ assessment, filing, forms }: { assessment: Assessment; filing: Filing; forms: OfficialForm[] }) {
  const { id } = assessment;
  const documents = filing.documents.filter((item) => item.action === 'send');
  const { done, all } = enteredOf(assessment, forms);
  return (
    <Screen title={f.send.title} {...at('senden')} thing="stamp">
      <ReviewNote assessment={assessment} filing={filing} onlyOpen />
      {done < all && (
        <p>
          {f.send.unticked(all - done)} <Link to={filingLink(id, 'werte')}>{f.send.untickedLink}</Link>
        </p>
      )}
      <ol className="filing-steps">
        <li>{f.send.check}</li>
        {filing.balance !== null && (
          <li>
            {f.send.compare(outcome(filing.balance))} <span className="muted">{f.send.differs}</span>
          </li>
        )}
        <li>{f.send.submit}</li>
        <li>{f.send.confirm}</li>
      </ol>
      <Documents title={f.send.documents} text={f.send.documentsOnline} items={documents} />
      <KeepReady items={filing.documents} />
      <Disclaimer />
      <SentForm id={id} route="online" year={filing.year} />
      <Next back={filingLink(id, 'werte')}>{null}</Next>
    </Screen>
  );
}
