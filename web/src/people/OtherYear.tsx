// The one question before another year of the same people starts: whether it is still for the same people.
import { useQueryClient } from '@tanstack/react-query';
import { useRef, useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { ApiError, api } from '../api';
import { ActionBar, BackLink, focusInvalid, SubmitButton } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { useYears } from '../hooks';
import { t } from '../texts';
import type { Assessment, Filing } from '../types';
import { ChoiceGroup, Field, TextInput, type Choice } from '../ui';
import { dueText } from './due';
import { changeOf, labelFor, personsOf } from './model';
import { p } from './texts';

export function OtherYear({ source, year }: { source: Assessment; year: number }) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const deadline = useYears().data?.deadlines[year];
  const people = personsOf(source).map((e) => ({ id: e.id, name: e.label || t.unnamed }));
  // One choice says both how and for whom: `single:p1`, or `joint`.
  const [choice, setChoice] = useState(source.filing === 'joint' ? 'joint' : `${source.filing}:${people[0]?.id}`);
  const [partner, setPartner] = useState('');
  const [error, setError] = useState<{ partner?: string; form?: string }>({});
  const [busy, setBusy] = useState(false);
  const saving = useRef(false);
  const form = useRef<HTMLFormElement>(null);
  const [filing, person] = choice.split(':') as [Filing, string | undefined];
  const couple = people.length > 1;

  const options: Choice<string>[] = [
    { value: 'joint', label: couple ? p.other.together(labelFor(people.map((one) => one.name))) : p.other.withPartner, hint: p.other.togetherHint },
    ...people.map((one) => ({ value: `separate:${one.id}`, label: p.other.apart(one.name), hint: p.other.apartHint })),
    ...people.map((one) => ({ value: `single:${one.id}`, label: p.other.alone(one.name), hint: p.other.aloneHint })),
  ];
  // What was right last year stands first.
  options.sort((a, b) => Number(b.value === initial(source, people[0]?.id)) - Number(a.value === initial(source, people[0]?.id)));

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (saving.current) return;
    if (filing === 'joint' && !couple && !partner.trim()) {
      setError({ partner: t.errors.nameRequired });
      return focusInvalid(form.current);
    }
    saving.current = true;
    setBusy(true);
    try {
      const { id } = await api.startOtherYear(source.id, { year, ...changeOf(source, filing, person, partner) });
      await client.invalidateQueries({ queryKey: ['cases'] });
      navigate(`/fall/${id}/los`);
    } catch (e) {
      setError({ form: e instanceof ApiError && e.status === 409 ? p.other.exists : t.saveFailed });
      saving.current = false;
      setBusy(false);
    }
  }

  return (
    <div className="flow flow--start">
      <form ref={form} className="step" onSubmit={(e) => void submit(e)} noValidate>
        <Heading title={p.other.title(year)} about={dueText(year, deadline)} intro={p.other.intro(source.year)} group="about" />
        <div className="start-questions">
          <div className="start-question">
            <Field labelId="who" label={p.other.who}>
              <ChoiceGroup<string> variant="list" labelledBy="who" options={options} selected={[choice]} onToggle={(value) => (setChoice(value), setError({}))} />
            </Field>
          </div>
          {filing === 'joint' && !couple && (
            <div className="card start-people">
              <div className="row">
                <Field htmlFor="partner" label={t.who.partner} error={error.partner}>
                  <TextInput id="partner" autoComplete="off" value={partner} aria-invalid={error.partner ? true : undefined} aria-describedby={error.partner ? 'partner-err' : undefined} onChange={(e) => (setPartner(e.target.value), setError({}))} />
                </Field>
              </div>
            </div>
          )}
        </div>
        <ActionBar>
          {error.form && (
            <p role="alert" className="ui-field-error">
              {error.form}
            </p>
          )}
          <div className="action-row">
            <BackLink to="/personen" />
            <SubmitButton busy={busy}>{p.other.next}</SubmitButton>
          </div>
        </ActionBar>
      </form>
    </div>
  );
}

const initial = (source: Assessment, first: string | undefined) => (source.filing === 'joint' ? 'joint' : `${source.filing}:${first}`);
