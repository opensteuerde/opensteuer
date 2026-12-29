// "Stimmt das noch?": everything that came along from another year on one page, to be changed in place.

import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { api } from '../api';
import { ActionBar, BackLink, focusInvalid, SubmitButton } from '../flow/ActionBar';
import { draftsOf } from '../flow/drafts';
import { Heading } from '../flow/Heading';
import { QuestionField } from '../flow/QuestionField';
import { formValue } from '../form';
import { useStore } from '../hooks';
import { formatMoney } from '../money';
import type { Case, Step } from '../plan';
import { labelOf } from '../questions';
import { t } from '../texts';
import { Hands } from '../voice/Hands';
import { phrases } from '../voice/phrases';
import type { Changes, Question } from '../types';
import { Button, ChoiceGroup, Icon, TopicIcon } from '../ui';
import { areaChanges, areasOf, confirmation, isEmpty, removal, type Area, type Subject } from './check';
import { p } from './texts';
import './people.css';

/** So many answers of one employer or home are shown at once. */
const ROWS = 3;

const nameOf = (area: Area) => `${t.groupNames[area.group]}${area.person ? `, ${area.person}` : ''}`;

interface Props {
  case: Case;
  steps: Step[];
  id: number;
  back: string;
  onDone: (to: string) => void;
}

export function CheckView({ case: c, steps, id, back, onDone }: Props) {
  const store = useStore();
  const [editing, setEditing] = useState<string | null>(null);
  const [use, setUse] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const from = c.assessment.previous?.year ?? c.assessment.interview.from_year ?? c.assessment.year - 1;
  const areas = areasOf(c, steps);
  const carried = c.assessment.previous?.carryforwards ?? [];
  const joint = c.assessment.filing === 'joint';

  async function run(action: () => Promise<unknown>): Promise<boolean> {
    if (saving.current) return false;
    saving.current = true;
    setBusy(true);
    setError(null);
    try {
      await action();
      return true;
    } catch {
      setError(t.saveFailed);
      return false;
    } finally {
      saving.current = false;
      setBusy(false);
    }
  }

  async function confirm(event: FormEvent) {
    event.preventDefault();
    if (editing) return setError(p.check.finishFirst);
    const stored = await run(async () => {
      if (carried.length > 0) await api.storeCarryforwards(id, use ? carried : []);
      await store(id, confirmation(c, areas));
    });
    if (stored) onDone('open');
  }

  // Closing a form gives the focus back to the button that opened it.
  const closed = useRef<string | null>(null);
  useEffect(() => {
    if (editing === null && closed.current) document.getElementById(`ck-edit-${closed.current}`)?.focus();
    closed.current = editing;
  }, [editing]);
  const change = (key: string | null) => {
    setError(null);
    setEditing(key);
  };
  const save = async (changes: Changes) => {
    if (await run(() => store(id, changes))) setEditing(null);
  };

  const shown = areas.filter((area) => !isEmpty(area) || area.key === editing);
  const empty = areas.filter((area) => isEmpty(area) && area.key !== editing);
  return (
    <div className="step ck">
      <Heading title={p.check.title} intro={p.check.intro(from)} />
      <Hands text={phrases.check} />
      <div className="ck-areas">
        {/* Alone there is no name above the areas; the outline still needs its level. */}
        {!joint && <h2 className="sr-only">{t.nav.entries}</h2>}
        {[...new Set(shown.map((area) => area.owner))].map((owner) => {
          const own = shown.filter((area) => area.owner === owner);
          return (
            <section key={owner} className="ck-owner" aria-label={own[0]?.person ?? t.nav.shared}>
              {joint && <h2>{own[0]?.person ?? t.nav.shared}</h2>}
              <div className="card">
                {own.map((area) =>
                  area.key === editing ? (
                    <AreaForm key={area.key} c={c} area={area} busy={busy} onSave={save} onRemove={(subject) => void run(() => store(id, removal(c, subject)))} onCancel={() => change(null)} />
                  ) : (
                    <div key={area.key} className="ck-area" data-tab={area.group}>
                      <AreaHead area={area}>
                        <Button id={`ck-edit-${area.key}`} variant="quiet" aria-label={p.check.changeNamed(nameOf(area))} disabled={busy} onClick={() => change(area.key)}>
                          {p.check.change}
                        </Button>
                      </AreaHead>
                      <Contents c={c} area={area} />
                    </div>
                  ),
                )}
              </div>
            </section>
          );
        })}
        {carried.length > 0 && (
          <section className="card ck-area" aria-labelledby="ck-left">
            <div className="ck-head">
              <h2 id="ck-left">{p.check.left(from)}</h2>
              <Button variant="secondary" className="ck-use" aria-pressed={use} onClick={() => setUse(!use)}>
                {use && <Icon name="check" />}
                {p.check.use}
              </Button>
            </div>
            <dl className="ck-rows" data-off={use ? undefined : ''}>
              {carried.map((item) => {
                const person = c.assessment.entities.find((e) => e.id === item.taxpayer_id);
                return (
                  <div key={`${item.taxpayer_id}-${item.pot}`}>
                    <dt>
                      {p.check.pots[item.pot]}
                      {joint && person ? `, ${labelOf(person, c.assessment.entities)}` : ''}
                    </dt>
                    <dd>{formatMoney(item.amount)}</dd>
                  </div>
                );
              })}
            </dl>
            <p className="ck-note">{p.check.leftHint}</p>
          </section>
        )}
        {c.assessment.previous?.complete === false && <p className="ck-warning">{p.check.unknownLoss(from)}</p>}
        {empty.length > 0 && (
          <section className="ck-empty" aria-labelledby="ck-add">
            <h2 id="ck-add">{p.check.add}</h2>
            <ul>
              {empty.map((area) => (
                <li key={area.key} data-tab={area.group}>
                  <Button aria-label={p.check.addNamed(nameOf(area))} disabled={busy} onClick={() => change(area.key)}>
                    <TopicIcon group={area.group} />
                    {nameOf(area)}
                  </Button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
      <form className="actions-form" onSubmit={(e) => void confirm(e)}>
        <ActionBar>
          {error && (
            <p role="alert" className="ui-field-error">
              {error}
            </p>
          )}
          <div className="action-row">
            <BackLink to={back} />
            <SubmitButton busy={busy}>{p.check.confirm}</SubmitButton>
          </div>
        </ActionBar>
      </form>
    </div>
  );
}

function AreaHead({ area, children }: { area: Area; children?: ReactNode }) {
  return (
    <div className="ck-head">
      <TopicIcon group={area.group} />
      <h3 id={`ck-${area.key}`} tabIndex={-1}>
        {t.groupNames[area.group]}
      </h3>
      {children}
    </div>
  );
}

const shownValue = (question: Question, value: boolean | string) => `${formValue(question, value).shown}${question.type === 'amount' ? '\u00a0€' : ''}`;

function Contents({ c, area }: { c: Case; area: Area }) {
  const rows = (questions: Question[]) => (
    <dl className="ck-rows">
      {questions.map((q) => (
        <div key={q.key}>
          <dt>{q.text?.label ?? q.key}</dt>
          <dd>{shownValue(q, c.values[q.key] as boolean | string)}</dd>
        </div>
      ))}
    </dl>
  );
  return (
    <>
      {area.chosen.length > 0 && <p className="ck-topics">{area.chosen.map((topic) => topic.label).join(' · ')}</p>}
      {area.subjects.map((subject) => (
        <div key={subject.key} className="ck-subject">
          {subject.name && <h4>{subject.name}</h4>}
          {subject.questions.length > 0 && rows(subject.questions.slice(0, ROWS))}
          {subject.questions.length > ROWS && (
            <details>
              <summary>
                {p.check.more(subject.questions.length - ROWS)}
                <Icon name="chevron" />
              </summary>
              {rows(subject.questions.slice(ROWS))}
            </details>
          )}
        </div>
      ))}
    </>
  );
}

interface FormProps {
  c: Case;
  area: Area;
  busy: boolean;
  onSave: (changes: Changes) => Promise<void>;
  onRemove: (subject: Subject) => void;
  onCancel: () => void;
}

function AreaForm({ c, area, busy, onSave, onRemove, onCancel }: FormProps) {
  const [chosen, setChosen] = useState(() => area.chosen.map((topic) => topic.id));
  const [drafts, setDrafts] = useState(() => draftsOf(area.subjects.flatMap((s) => s.questions), c.values));
  const [errors, setErrors] = useState<Record<string, string>>({});
  const form = useRef<HTMLFormElement>(null);
  // A form opened from the end of the page stands further up.
  useEffect(() => {
    form.current?.querySelector('h3')?.focus({ preventScroll: true });
    form.current?.scrollIntoView?.({ block: 'nearest' });
  }, []);

  function submit(event: FormEvent) {
    event.preventDefault();
    const result = areaChanges(c, area, chosen, drafts);
    setErrors(result.errors);
    if (Object.keys(result.errors).length > 0) return focusInvalid(form.current);
    void onSave(result.changes);
  }

  function toggle(topicId: string) {
    const topics = area.step?.topics ?? [];
    setChosen((now) => {
      if (now.includes(topicId)) return now.filter((id) => id !== topicId && !topics.find((topic) => topic.id === id)?.implies.includes(topicId));
      return [...new Set([...now, topicId, ...(topics.find((topic) => topic.id === topicId)?.implies ?? [])])];
    });
  }

  return (
    <form ref={form} className="ck-area ck-area--open" data-tab={area.group} aria-label={nameOf(area)} onSubmit={submit} noValidate>
      <AreaHead area={area} />
      {area.step && (
        <ChoiceGroup<string>
          variant="tiles"
          label={p.check.applies}
          options={area.step.topics.map((topic) => ({ value: topic.id, label: topic.label, hint: topic.hint, icon: <TopicIcon topic={topic.icon} /> }))}
          selected={chosen}
          onToggle={toggle}
          disabled={busy}
        />
      )}
      {area.subjects.map((subject) => (
        <div key={subject.key} className="ck-subject">
          {subject.name && (
            <div className="ck-name">
              <h4>{subject.name}</h4>
              {(subject.entity || subject.item) && (
                <Button variant="quiet" aria-label={p.check.removeNamed(subject.name)} disabled={busy} onClick={() => onRemove(subject)}>
                  <Icon name="remove" />
                  {p.check.remove}
                </Button>
              )}
            </div>
          )}
          {subject.questions.map((q) => (
            <QuestionField
              key={q.key}
              question={q}
              single={false}
              value={drafts[q.key]}
              error={errors[q.key]}
              disabled={busy}
              onChange={(value) => {
                setDrafts((now) => ({ ...now, [q.key]: value }));
                setErrors(({ [q.key]: _, ...rest }) => rest);
              }}
            />
          ))}
        </div>
      ))}
      <div className="action-row ck-buttons">
        <Button variant="quiet" disabled={busy} onClick={onCancel}>
          {p.check.cancel}
        </Button>
        <Button type="submit" variant="primary" busy={busy}>
          {p.check.done}
        </Button>
      </div>
    </form>
  );
}
