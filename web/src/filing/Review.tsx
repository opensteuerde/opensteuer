/**
 * The look at the values that matter before filing, one at a time and beside the paper. Which ones is decided by the
 * server (review.py); what was confirmed is kept with the case and counts as long as the value is the same.
 */
import { useQueryClient } from '@tanstack/react-query';
import { useEffect, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { ApiError } from '../api';
import { expectation, fromInput, toInput } from '../answers';
import { formValue } from '../form';
import { useCatalogue, useInterviewState, useStore } from '../hooks';
import { canonicalDecimal } from '../money';
import { labelOf, questionLink, questionOfKey } from '../questions';
import { t } from '../texts';
import type { Assessment, Question } from '../types';
import { Button, buttonClass, Field, Icon, TextInput } from '../ui';
import { filingLink, Next, Screen } from './parts';
import { f } from './texts';
import type { Filing, Reason, ReviewItem } from './types';

const r = f.review;

const isConfirmed = (assessment: Assessment, item: ReviewItem) => {
  const said = assessment.interview.checked?.[item.key];
  return said !== undefined && canonicalDecimal(said) === canonicalDecimal(item.value);
};

const itemsOf = (filing: Filing): ReviewItem[] => filing.review?.items ?? [];

/** What nobody has confirmed yet, or what has changed since. */
export const openItems = (assessment: Assessment, filing: Filing): ReviewItem[] => itemsOf(filing).filter((item) => !isConfirmed(assessment, item));

const lookLink = (id: number, key = '') => `${filingLink(id, 'pruefen')}${key && `&zahl=${encodeURIComponent(key)}`}`;

/** The name of the paper without the line on it: "Lohnsteuerbescheinigung". */
const paperOf = (question: Question) => /^(.*?)(?=,| Nr\. | Zeile |\. |$)/.exec(question.text?.where_to_find ?? '')?.[1] ?? '';

/** "Bruttoarbeitslohn (Nr. 3)" as it is printed: the number in front, the name behind it. */
function printed(question: Question): { no: string | null; name: string } {
  const label = question.text?.label ?? question.key;
  const found = /^(.*?) \((?:Nr\.|Zeile) (\w+)\)$/.exec(label);
  return found ? { no: found[2] as string, name: found[1] as string } : { no: null, name: label };
}

/** One line on the way: what is still open, or that all was compared. */
export function ReviewNote({ assessment, filing, onlyOpen = false }: { assessment: Assessment; filing: Filing; onlyOpen?: boolean }) {
  const items = itemsOf(filing);
  const open = openItems(assessment, filing).length;
  if (items.length === 0 || (onlyOpen && open === 0)) return null;
  return (
    <Link to={lookLink(assessment.id)} className="card filing-note" data-open={open > 0 || undefined}>
      <Icon name={open > 0 ? 'find' : 'check'} size={20} />
      <span>
        <strong>{open > 0 ? r.open(open) : r.all(items.length)}</strong>
        {open > 0 && <span className="meta">{r.openText}</span>}
      </span>
      <Icon name="next" size={20} />
    </Link>
  );
}

export function Look({ assessment, filing }: { assessment: Assessment; filing: Filing }) {
  const catalogue = useCatalogue(assessment.year);
  const wanted = useSearchParams()[0].get('zahl');
  if (!catalogue.data) return <p className="page muted">{f.loading}</p>;
  const questionOf = (item: ReviewItem) => questionOfKey(catalogue.data.questions, item.key, assessment.entities, assessment.filing === 'joint');
  const items = itemsOf(filing).flatMap((item) => {
    const question = questionOf(item);
    return question ? [{ item, question }] : [];
  });
  const at = items.findIndex(({ item }) => item.key === wanted);
  if (at >= 0) return <One key={wanted} assessment={assessment} filing={filing} items={items} at={at} />;
  return <Overview assessment={assessment} filing={filing} items={items} />;
}

interface Shown {
  item: ReviewItem;
  question: Question;
}

/** Employer, pension or person the value belongs to; the person only where there are two. */
function ownerOf(assessment: Assessment, key: string): string | null {
  const [, unit] = key.split('.');
  const entity = assessment.entities.find((e) => e.id === unit);
  if (!entity || !key.includes('.') || (entity.kind === 'taxpayer' && assessment.filing !== 'joint')) return null;
  return labelOf(entity, assessment.entities);
}

const valueOf = ({ item, question }: Shown) => `${formValue(question, item.value).shown}${question.type === 'amount' ? '\u00a0€' : ''}`;

/** Before the first value what it is about; afterwards the values with what was said about them. */
function Overview({ assessment, filing, items }: { assessment: Assessment; filing: Filing; items: Shown[] }) {
  const navigate = useNavigate();
  const change = useInterviewState(assessment.id);
  const { id } = assessment;
  const open = openItems(assessment, filing).filter((item) => items.some((shown) => shown.item === item));
  const done = open.length === 0;
  const unusual = open.filter((item) => item.reasons.length > 0).length;
  const papers = [...new Set(items.map(({ question }) => paperOf(question)).filter(Boolean))];
  const begun = open.length < items.length;
  const others = filing.review?.others ?? 0;
  return (
    <Screen title={done ? r.doneTitle : r.title(open.length)} lead={done ? undefined : r.text} thing={done ? 'stamp' : 'glasses'}>
      {!done && (
        <p>
          {r.time(open.length)}
          {unusual > 0 && <strong> {r.unusual(unusual)}</strong>}
        </p>
      )}
      {!done && !begun && (
        <section>
          <h2>{r.papers}</h2>
          <ul className="card filing-names">
            {papers.map((paper) => (
              <li key={paper}>
                <Icon name="form" size={20} />
                {paper}
              </li>
            ))}
          </ul>
        </section>
      )}
      {begun && (
        <ul className="card filing-seen">
          {items.map((shown) => (
            <li key={shown.item.key}>
              <Link to={lookLink(id, shown.item.key)}>
                <span className="filing-seen-mark" data-done={isConfirmed(assessment, shown.item) || undefined}>
                  {isConfirmed(assessment, shown.item) && <Icon name="check" size={20} />}
                </span>
                <span>
                  {printed(shown.question).name}
                  <span className="meta">{[ownerOf(assessment, shown.item.key), shown.item.origin === 'estimate' && r.estimated].filter(Boolean).join(', ')}</span>
                </span>
                <strong className="filing-num">{valueOf(shown)}</strong>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {done && <p className="muted">{r.doneText}</p>}
      {others > 0 && (begun || done) && (
        <p>
          {r.others(others)} <Link to={`/fall/${id}/formular`}>{r.othersLink}</Link>
        </p>
      )}
      {done ? (
        <div className="filing-next">
          <Link to={filingLink(id, filing.submission ? 'weg' : '')} className={buttonClass('primary')}>
            {r.go}
          </Link>
        </div>
      ) : (
        <>
          <div className="filing-next">
            <Link to={lookLink(id, open[0]?.key)} className={buttonClass('primary')}>
              {begun ? r.resume : r.start}
            </Link>
            <Button
              variant="quiet"
              onClick={() => {
                change(() => ({ check_skipped: true }));
                navigate(filingLink(id, 'weg'));
              }}
            >
              {r.skip}
            </Button>
          </div>
          <p className="meta">{r.skipNote}</p>
        </>
      )}
    </Screen>
  );
}

function reasonText(reason: Reason, assessment: Assessment): string {
  if (reason.code === 'days') return r.reasons.days(assessment.year, reason.workdays);
  if (reason.code === 'days_sum') return r.reasons.days_sum(assessment.year, reason.workdays, reason.total);
  if (reason.code === 'twice') {
    const other = assessment.entities.find((e) => e.id === reason.other);
    return r.reasons.twice(other ? labelOf(other, assessment.entities) : '');
  }
  return r.reasons[reason.code];
}

function One({ assessment, filing, items, at }: { assessment: Assessment; filing: Filing; items: Shown[]; at: number }) {
  const { id } = assessment;
  const { item, question } = items[at] as Shown;
  const navigate = useNavigate();
  const client = useQueryClient();
  const store = useStore();
  const change = useInterviewState(id);
  const form = useRef<HTMLFormElement>(null);
  const [text, setText] = useState<string | null>(null);
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const editing = text !== null;
  useEffect(() => {
    if (!editing) return;
    const input = form.current?.querySelector('input');
    input?.focus();
    input?.select();
  }, [editing]);

  const { no, name } = printed(question);
  const before = items[at - 1];
  const estimate = item.origin === 'estimate';
  /** The next one nobody has looked at, first behind this one; the list of all when there is none. */
  const go = () => {
    const rest = [...items.slice(at + 1), ...items.slice(0, at)].find((shown) => !isConfirmed(assessment, shown.item));
    navigate(lookLink(id, rest?.item.key));
  };

  function confirm() {
    change((interview) => ({ checked: { ...interview.checked, [item.key]: item.value } }));
    go();
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    const read = fromInput(question, text ?? '');
    if ('error' in read) return setError(read.error);
    setBusy(true);
    setError(undefined);
    try {
      await store(id, { facts: { [item.key]: read.value }, interview: { ...assessment.interview, checked: { ...assessment.interview.checked, [item.key]: read.value } } });
    } catch (e) {
      setBusy(false);
      return setError(e instanceof ApiError && e.status === 422 ? expectation(question) : t.saveFailed);
    }
    // Another value can make the one beside it plausible, or the result incomplete.
    await Promise.all([['filing', id], ['forms', id]].map((queryKey) => client.invalidateQueries({ queryKey })));
    go();
  }

  const facts: [string, string][] = [
    [r.where, question.text?.where_to_find ?? ''],
    [r.from, item.via ? (r.via[item.via] as string) : (t.why.origins[item.origin] ?? item.origin)],
  ];
  if (item.previous !== null) facts.push([r.before(filing.review?.previous_year ?? null), valueOf({ item: { ...item, value: item.previous }, question })]);
  const list = (
    <nav aria-label={r.list}>
      <ol className="filing-forms">
        {items.map((shown, n) => (
          <li key={shown.item.key}>
            <Link to={lookLink(id, shown.item.key)} aria-current={n === at ? 'step' : undefined}>
              <span className="filing-forms-mark">{isConfirmed(assessment, shown.item) ? <Icon name="check" size={20} /> : n + 1}</span>
              <span>
                {printed(shown.question).name}
                <span className="filing-forms-count">{isConfirmed(assessment, shown.item) ? r.seen : r.notSeen}</span>
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </nav>
  );
  return (
    <Screen title={name} count={r.count(at + 1, items.length)} progress={{ at: at + 1, of: items.length }} lead={ownerOf(assessment, item.key)} aside={list}>
      <div className="card filing-slip" data-unusual={item.reasons.length > 0 || undefined}>
        <p className="filing-slip-line">
          <span>
            {no && <span className="filing-slip-no">{no}</span>}
            {no ? name : question.text?.question}
          </span>
          <strong>{valueOf({ item, question })}</strong>
        </p>
        {item.reasons.map((reason) => (
          <p key={reason.code} className="filing-doubt">
            <Icon name="alert" size={20} />
            {reasonText(reason, assessment)}
          </p>
        ))}
        <dl>
          {facts.map(
            ([label, value]) =>
              value && (
                <div key={label}>
                  <dt>{label}</dt>
                  <dd>{value}</dd>
                </div>
              ),
          )}
        </dl>
      </div>
      {editing ? (
        <form ref={form} className="filing-correct" onSubmit={(event) => void save(event)} noValidate>
          <Field htmlFor="right-value" label={r.field} error={error}>
            <TextInput
              id="right-value"
              unit={question.type === 'amount' ? '€' : undefined}
              inputMode={question.type === 'amount' ? 'decimal' : 'numeric'}
              autoComplete="off"
              value={text}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? 'right-value-err' : undefined}
              onChange={(event) => (setText(event.target.value), setError(undefined))}
            />
          </Field>
          <div className="filing-next">
            <Button type="submit" variant="primary" busy={busy} busyText={r.saving}>
              {r.save}
            </Button>
            <Button variant="quiet" disabled={busy} onClick={() => (setText(null), setError(undefined))}>
              {r.cancel}
            </Button>
          </div>
        </form>
      ) : (
        <div className="filing-answer">
          <Button variant="primary" onClick={confirm}>
            {!estimate && <Icon name="check" />}
            {estimate ? r.estimate : r.right}
          </Button>
          {item.sum ? (
            <Link to={questionLink(id, question)} className={buttonClass('secondary')}>
              {r.change}
            </Link>
          ) : (
            <Button onClick={() => setText(toInput(question, item.value))}>{r.change}</Button>
          )}
        </div>
      )}
      <Next back={lookLink(id, before?.item.key)}>{null}</Next>
    </Screen>
  );
}
