// What the files leave open, one kind of question per page. Every answer is sent at the end of its page; the server
// says what is still open afterwards.

import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { parseDate } from '../answers';
import { ActionBar, BackLink, focusInvalid, SubmitButton } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { parseMoney } from '../money';
import { t } from '../texts';
import { buttonClass, ChoiceGroup, Field, Icon, TextInput, type Choice } from '../ui';
import { Link } from 'react-router';
import { cryptoApi, type CryptoAnswers, type CryptoView, type Movement } from './api';
import type { PageProps } from './CryptoPage';
import { FileButton, useUpload } from './Files';
import { parseQuantity, priceFile, quantity } from './format';
import { ct } from './texts';

const KINDS = ['files', 'airdrops', 'purposes', 'origins', 'purchases', 'move_order', 'values'] as const;
type Kind = (typeof KINDS)[number];

/** The first kind of question that is still open. */
export function openKind(view: CryptoView): Kind | null {
  return KINDS.find((kind) => (kind === 'move_order' ? view.questions.move_order : view.questions[kind].length > 0)) ?? null;
}

interface Draft {
  choice?: string;
  acquired?: string;
  cost?: string;
  quantity?: string;
}
type Drafts = Record<string, Draft>;
type Errors = Record<string, string>;

const isPurchase = (kind: Kind, draft: Draft) => kind === 'purchases' || draft.choice === 'bought';

/** What is wrong with the answer to one movement, by field; empty if it can be sent. */
function check(kind: Kind, movement: Movement, draft: Draft): Errors {
  const errors: Errors = {};
  const say = (field: string, text: string) => (errors[`${movement.event}-${field}`] = text);
  if (['airdrops', 'purposes', 'origins'].includes(kind) && !draft.choice) say('choice', ct.questions.choose);
  if (isPurchase(kind, draft)) {
    const acquired = parseDate(draft.acquired?.trim() ?? '');
    if (!acquired) say('acquired', t.errors.date);
    else if (acquired > movement.day) say('acquired', ct.questions.before(movement.day));
    if (kind === 'purchases' && !parseQuantity(draft.quantity ?? quantity(movement.quantity))) say('quantity', ct.questions.quantity);
  }
  if (kind === 'values' || isPurchase(kind, draft)) {
    const cost = parseMoney(draft.cost ?? '');
    if (!cost.ok) say('cost', cost.error === 'decimals' ? t.errors.amountDecimals : t.errors.amount);
    else if (cost.value.startsWith('-')) say('cost', t.errors.amount);
  }
  return errors;
}

const money = (draft: Draft) => {
  const parsed = parseMoney(draft.cost ?? '');
  return parsed.ok ? parsed.value : '';
};

function answersOf(kind: Kind, movements: Movement[], drafts: Drafts): CryptoAnswers {
  const each = <T,>(value: (draft: Draft, movement: Movement) => T) => Object.fromEntries(movements.map((m) => [m.event, value(drafts[m.event] ?? {}, m)]));
  const acquired = (draft: Draft) => parseDate(draft.acquired?.trim() ?? '') ?? '';
  if (kind === 'airdrops') return { airdrops: each((d) => d.choice === 'yes') };
  if (kind === 'purposes') return { purposes: each((d) => d.choice as 'own' | 'paid' | 'gift') };
  if (kind === 'origins') return { origins: each((d) => (d.choice === 'own' ? { own: true } : { acquired: acquired(d), cost: money(d) })) };
  if (kind === 'values') return { values: each(money) };
  return {
    purchases: movements.map((m) => {
      const draft = drafts[m.event] ?? {};
      return { wallet: m.wallet, coin: m.coin, quantity: parseQuantity(draft.quantity ?? quantity(m.quantity)) ?? '', acquired: acquired(draft), cost: money(draft) };
    }),
  };
}

export function Questions(props: PageProps) {
  const { id, person, view, onView, go } = props;
  // The page stays on its kind while it is on screen; the next one is a new page.
  const kind = useRef(openKind(view)).current as Kind;
  const [drafts, setDrafts] = useState<Drafts>({});
  const [errors, setErrors] = useState<Errors>({});
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  const movements = kind === 'files' || kind === 'move_order' ? [] : view.questions[kind];
  const change = (key: string, field: keyof Draft, value: string) => {
    setDrafts((old) => ({ ...old, [key]: { ...old[key], [field]: value } }));
    setErrors(({ [`${key}-${field}`]: _, ...rest }) => rest);
  };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    const chosen = drafts.all?.choice;
    let found: Errors = {};
    let answers: CryptoAnswers;
    if (kind === 'files') {
      for (const file of view.questions.files) if (!drafts[file]?.choice) found[`${file}-choice`] = ct.questions.rejected.needed;
      answers = { accept_files: view.questions.files };
    } else if (kind === 'move_order') {
      if (!chosen) found['all-choice'] = ct.questions.choose;
      answers = { move_order: chosen as 'oldest' | 'newest' };
    } else {
      found = Object.assign({}, ...movements.map((m) => check(kind, m, drafts[m.event] ?? {})));
      answers = answersOf(kind, movements, drafts);
    }
    setErrors(found);
    if (Object.keys(found).length > 0) return focusInvalid(form.current);
    setBusy(true);
    setFailed(false);
    try {
      const next = await cryptoApi.answer(id, person, answers);
      onView(next);
      setDrafts({});
      setBusy(false);
      go(openKind(next) ? 'fragen' : 'ergebnis');
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  const choice = (key: string, label: string, options: Choice<string>[]) => (
    <Field label={<span className="sr-only">{label}</span>} labelId={`${key}-label`} error={errors[`${key}-choice`]}>
      <ChoiceGroup variant={options.length > 2 || options.some((o) => o.label.length > 12) ? 'list' : 'segments'} options={options} selected={drafts[key]?.choice ? [drafts[key].choice] : []} labelledBy={`${key}-label`} disabled={busy} onToggle={(value) => change(key, 'choice', value)} />
    </Field>
  );

  const input = (key: string, field: 'acquired' | 'cost' | 'quantity', label: string, preset = '') => {
    const name = `${key}-${field}`;
    return (
      <Field htmlFor={name} label={label} error={errors[name]}>
        <TextInput
          id={name}
          autoComplete="off"
          inputMode={field === 'acquired' ? 'numeric' : 'decimal'}
          placeholder={field === 'acquired' ? 'TT.MM.JJJJ' : undefined}
          unit={field === 'cost' ? '€' : undefined}
          value={drafts[key]?.[field] ?? preset}
          disabled={busy}
          aria-invalid={errors[name] ? true : undefined}
          aria-describedby={errors[name] ? `${name}-err` : undefined}
          onChange={(e) => change(key, field, e.target.value)}
        />
      </Field>
    );
  };

  const item = (m: Movement, title: string, line: string | null, body: ReactNode) => (
    <li key={m.event} className="row crypto-question">
      <h2>{title}</h2>
      {line && <p className="crypto-soft">{line}</p>}
      {body}
    </li>
  );

  const q = ct.questions;
  const texts = { files: q.rejected, move_order: q.moveOrder, airdrops: q.airdrops, purposes: q.purposes, origins: q.origins, purchases: q.purchases, values: q.values }[kind];
  const purchase = (m: Movement) => (
    <div className="crypto-fields">
      {kind === 'purchases' && input(m.event, 'quantity', q.howMany, quantity(m.quantity))}
      {input(m.event, 'acquired', q.when)}
      {input(m.event, 'cost', q.price)}
    </div>
  );

  return (
    <form ref={form} className="step" onSubmit={(e) => void submit(e)} noValidate>
      <Heading title={texts.title} about={props.about} intro={texts.intro} group="money" />
      {kind === 'files' && view.files.filter((f) => view.questions.files.includes(f.id)).map((file) => <Rejected key={file.id} file={file}>{choice(file.id, file.name, [{ value: 'yes', label: q.rejected.accept, hint: q.rejected.acceptHint }])}</Rejected>)}
      {kind === 'move_order' && (
        <div className="ledger">
          <div className="row row--single">
            {choice('all', q.moveOrder.title, [
              { value: 'oldest', label: q.moveOrder.oldest },
              { value: 'newest', label: q.moveOrder.newest },
            ])}
          </div>
        </div>
      )}
      {movements.length > 0 && (
        <ul className="ledger crypto-list">
          {movements.map((m) => {
            if (kind === 'airdrops') return item(m, q.airdrops.item(m), null, choice(m.event, q.airdrops.item(m), [{ value: 'yes', label: q.airdrops.yes }, { value: 'no', label: q.airdrops.no }]));
            if (kind === 'purposes')
              return item(
                m,
                q.purposes.item(m),
                q.purposes.from(m),
                choice(m.event, q.purposes.item(m), [
                  { value: 'own', label: q.purposes.own },
                  { value: 'paid', label: q.purposes.paid },
                  { value: 'gift', label: q.purposes.gift },
                ]),
              );
            if (kind === 'origins')
              return item(
                m,
                q.origins.item(m),
                q.origins.at(m),
                <>
                  {choice(m.event, q.origins.item(m), [
                    { value: 'own', label: q.origins.own },
                    { value: 'bought', label: q.origins.bought, hint: q.origins.boughtHint },
                  ])}
                  {drafts[m.event]?.choice === 'bought' && purchase(m)}
                </>,
              );
            if (kind === 'purchases') return item(m, q.purchases.item(m), q.purchases.at(m), purchase(m));
            return (
              <li key={m.event} className="row crypto-value">
                <Field htmlFor={`${m.event}-cost`} label={q.values.item(m)} hint={q.values.on(m)} error={errors[`${m.event}-cost`]}>
                  <TextInput id={`${m.event}-cost`} unit="€" inputMode="decimal" autoComplete="off" value={drafts[m.event]?.cost ?? ''} disabled={busy} aria-invalid={errors[`${m.event}-cost`] ? true : undefined} aria-describedby={errors[`${m.event}-cost`] ? `${m.event}-cost-err` : undefined} onChange={(e) => change(m.event, 'cost', e.target.value)} />
                </Field>
              </li>
            );
          })}
        </ul>
      )}
      {(kind === 'purposes' || kind === 'purchases') && (
        <p className="crypto-soft">
          {texts === q.purposes ? q.purposes.file : q.purchases.file} <Link to={`/fall/${id}/krypto/${person}`}>{q.rejected.toFiles}</Link>
        </p>
      )}
      {kind === 'values' && <Prices {...props} movements={movements} />}
      <ActionBar>
        {failed && (
          <p role="alert" className="ui-field-error">
            {ct.failed}
          </p>
        )}
        <div className="action-row">
          <BackLink to={`/fall/${id}/krypto/${person}`} />
          <Link to={props.home} className={buttonClass('quiet')}>
            {ct.later}
          </Link>
          <SubmitButton busy={busy}>{ct.next}</SubmitButton>
        </div>
      </ActionBar>
    </form>
  );
}

const SHOWN_ROWS = 6;

/** The rows of one file that were not read, and the decision about them. */
function Rejected({ file, children }: { file: CryptoView['files'][number]; children: ReactNode }) {
  const q = ct.questions.rejected;
  const left = file.rejected.length - SHOWN_ROWS;
  return (
    <section className="ledger crypto-rejected" aria-label={file.name}>
      <h2 className="crypto-name">{file.name}</h2>
      {file.notes.includes('balance_gap') && <p>{q.gap}</p>}
      {file.rejected.length > 0 && (
        <ul>
          {file.rejected.slice(0, SHOWN_ROWS).map((row) => (
            <li key={row.row}>
              <strong>{q.line(row.row)}</strong> <span>{q.reasons[row.reason]}</span>
              <span className="crypto-soft">{row.text}</span>
            </li>
          ))}
          {left > 0 && <li className="crypto-soft">{q.more(left)}</li>}
        </ul>
      )}
      {children}
    </section>
  );
}

/** Daily prices from files the person loads from the archive of Kraken; nothing is fetched. */
function Prices({ movements, ...props }: PageProps & { movements: Movement[] }) {
  const { reading, error, upload } = useUpload(props);
  // The coin received names the value of a swap, else the coin given.
  const files = [...new Set(movements.map((m) => priceFile(m.into?.[0] ?? m.coin)))];
  const v = ct.questions.values;
  return (
    <details className="more">
      <summary>
        <span>{v.files}</span>
        <span className="more-names">{v.filesHint}</span>
        <Icon name="chevron" />
      </summary>
      <div className="ledger crypto-prices">
        <p>{v.filesText}</p>
        <ul>
          {files.map((name) => (
            <li key={name}>
              <code>{name}</code>
            </li>
          ))}
        </ul>
        <FileButton reading={reading} label={v.files} onFiles={(chosen) => void upload(chosen)} />
        {error && (
          <p role="alert" className="ui-field-error">
            {error}
          </p>
        )}
      </div>
    </details>
  );
}
