/**
 * The notice of the tax office beside our result. A mechanical comparison (ADR-0006): which figure differs,
 * by how much, the paragraph it stands on and the last day for an objection. No opinion on who is right.
 */
import { useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { formatDate } from '../dashboard/model';
import { focusInvalid } from '../flow/ActionBar';
import { absMoney, formatMoney, formatMoneyPlain, parseMoney, signOf } from '../money';
import type { Assessment } from '../types';
import { Button, buttonClass, ChoiceGroup, Field, Icon, TextInput } from '../ui';
import { useSubmission } from './api';
import { filingLink, law, Next, outcome, Screen } from './parts';
import { today } from './SentForm';
import { f } from './texts';
import type { Figure, Notice, NoticeInput, NoticeRow, Submission } from './types';

type Typed = Exclude<Figure, 'balance'>;
const TYPED: Typed[] = ['taxable_income', 'assessed_income_tax', 'solidarity_surcharge', 'church_tax'];

export function NoticeForm({ id, sent }: { id: number; sent: Submission }) {
  const navigate = useNavigate();
  const submission = useSubmission(id);
  const form = useRef<HTMLFormElement>(null);
  const before = sent.notice;
  const shown = (figure: Figure) => {
    const value = before?.figures[figure];
    return value === undefined ? '' : formatMoneyPlain(absMoney(value));
  };
  const [dated, setDated] = useState(before?.dated ?? '');
  const [refund, setRefund] = useState(signOf(before?.figures.balance ?? sent.figures.balance) <= 0);
  const [texts, setTexts] = useState<Record<Figure, string>>(() => ({
    balance: shown('balance'),
    taxable_income: shown('taxable_income'),
    assessed_income_tax: shown('assessed_income_tax'),
    solidarity_surcharge: shown('solidarity_surcharge'),
    church_tax: shown('church_tax'),
  }));
  const [errors, setErrors] = useState<Partial<Record<Figure | 'dated', string>>>({});
  // Surcharges we do not expect stay out of the way, unless the notice before had them.
  const asked = TYPED.filter((figure) => ['taxable_income', 'assessed_income_tax'].includes(figure) || signOf(sent.figures[figure]) !== 0 || before?.figures[figure] !== undefined);

  function submit(event: FormEvent) {
    event.preventDefault();
    const found: typeof errors = {};
    const figures: NoticeInput['figures'] = {};
    if (dated === '' || dated < sent.sent_on || dated > today()) found.dated = f.notice.datedError;
    for (const figure of ['balance', ...asked] as Figure[]) {
      const parsed = parseMoney(texts[figure]);
      if (parsed.ok && !parsed.value.startsWith('-')) figures[figure] = figure === 'balance' && refund && signOf(parsed.value) !== 0 ? `-${parsed.value}` : parsed.value;
      else if (figure === 'balance' || (!parsed.ok && parsed.error !== 'empty') || parsed.ok) found[figure] = f.notice.amountError;
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return focusInvalid(form.current);
    submission.mutate({ do: 'notice', notice: { dated, figures } }, { onSuccess: () => navigate(filingLink(id, 'vergleich')) });
  }

  const amount = (figure: Figure, label: string, hint?: string) => (
    <Field key={figure} htmlFor={`notice-${figure}`} label={label} hint={hint} error={errors[figure]}>
      <TextInput
        id={`notice-${figure}`}
        unit="€"
        inputMode="decimal"
        value={texts[figure]}
        aria-invalid={errors[figure] ? true : undefined}
        aria-describedby={errors[figure] ? `notice-${figure}-err` : undefined}
        onChange={(event) => setTexts({ ...texts, [figure]: event.target.value })}
      />
    </Field>
  );

  return (
    <Screen title={f.notice.title} thing="glasses">
      <p className="muted">{f.notice.intro}</p>
      <form ref={form} className="filing-notice" onSubmit={submit} noValidate>
        <Field htmlFor="notice-dated" label={f.notice.dated} hint={f.notice.datedHint} error={errors.dated}>
          <TextInput
            id="notice-dated"
            type="date"
            value={dated}
            min={sent.sent_on}
            max={today()}
            aria-invalid={errors.dated ? true : undefined}
            aria-describedby={errors.dated ? 'notice-dated-err' : undefined}
            onChange={(event) => setDated(event.target.value)}
          />
        </Field>
        <Field labelId="notice-kind" label={f.notice.balance}>
          <ChoiceGroup<boolean>
            labelledBy="notice-kind"
            options={[
              { value: true, label: f.notice.refund },
              { value: false, label: f.notice.payment },
            ]}
            selected={[refund]}
            onToggle={setRefund}
          />
        </Field>
        {amount('balance', f.notice.amount)}
        {asked.map((figure) => amount(figure, f.notice.figures[figure], figure === 'church_tax' ? f.notice.churchHint : undefined))}
        {submission.isError && (
          <p className="ui-field-error" role="alert">
            {f.failed}
          </p>
        )}
        <Next back={filingLink(id)}>
          <Button type="submit" variant="primary" busy={submission.isPending} busyText={f.notice.saving}>
            {f.notice.submit}
          </Button>
        </Next>
      </form>
    </Screen>
  );
}

function Row({ row }: { row: NoticeRow }) {
  const balance = row.figure === 'balance';
  const shown = balance ? outcome : formatMoney;
  return (
    <li data-same={row.same}>
      <h2>{balance ? f.compare.balance : f.notice.figures[row.figure as Typed]}</h2>
      <dl>
        <div>
          <dt>{f.compare.theirs}</dt>
          <dd>
            <span>{shown(row.notice)}</span>
          </dd>
        </div>
        <div>
          <dt>{f.compare.yours}</dt>
          <dd>{shown(row.ours)}</dd>
        </div>
      </dl>
      {row.same ? (
        <p className="filing-equal">
          <Icon name="check" size={20} /> {f.compare.equal}
        </p>
      ) : (
        <p>
          {f.compare.lines[row.figure](signOf(row.delta) > 0, formatMoney(absMoney(row.delta)))}
          {row.citation && <span className="meta"> {law(row.citation)}</span>}
        </p>
      )}
    </li>
  );
}

export function Compare({ id, sent, notice, assessment }: { id: number; sent: Submission; notice: Notice; assessment: Assessment }) {
  const different = notice.rows.filter((row) => !row.same).length;
  const nameOf = (entity: string | null) => (assessment.filing === 'joint' && assessment.entities.find((e) => e.id === entity)?.label) || null;
  const { deadline } = notice;
  return (
    <Screen title={different === 0 ? f.compare.same : f.compare.differs(different)}>
      <ul className="card filing-compare">
        {/* What it comes to stands first. */}
        {[...notice.rows].sort((a, b) => Number(b.figure === 'balance') - Number(a.figure === 'balance')).map((row) => (
          <Row key={row.figure} row={row} />
        ))}
      </ul>
      {different === 0 && <p>{f.compare.calm}</p>}
      {different > 0 && (
        <section>
          <h2>{f.compare.where}</h2>
          <p className="muted">{f.compare.whereText}</p>
          <ul className="card filing-ours">
            {sent.steps
              .filter((step) => step.block === 'income')
              .map((step, i) => (
                <li key={i} data-total={step.op === 'equals' || undefined}>
                  <span>{[step.label, nameOf(step.entity)].filter(Boolean).join(', ')}</span>
                  <span className="filing-num">{formatMoney(step.op === 'subtract' ? `-${step.amount}` : step.amount)}</span>
                </li>
              ))}
          </ul>
        </section>
      )}
      {different > 0 && <section className="filing-objection">
        <h2>{f.compare.objection}</h2>
        {deadline ? (
          <>
            <p>
              <strong>{f.compare.until(formatDate(deadline.objection))}</strong> {f.compare.how}
            </p>
            <details className="filing-more">
              <summary>{f.compare.whyDate}</summary>
              <p>{f.compare.untilNote(formatDate(deadline.announced), law(`${deadline.announced_citation}; ${deadline.objection_citation}`))}</p>
            </details>
          </>
        ) : (
          <p>
            {f.compare.noDate} {f.compare.how}
          </p>
        )}
        <p>{f.compare.help}</p>
      </section>}
      <Next back={filingLink(id)}>
        <Link to={filingLink(id, 'bescheid')} className={buttonClass('secondary')}>
          {f.compare.edit}
        </Link>
      </Next>
    </Screen>
  );
}
