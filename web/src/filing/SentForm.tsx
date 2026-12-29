import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router';
import { Button, Field, TextInput } from '../ui';
import { useSubmission } from './api';
import { filingLink } from './parts';
import { f } from './texts';
import type { Route } from './types';

/** The day here, not in Greenwich: just after midnight the two differ. */
export function today(): string {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((part) => String(part).padStart(2, '0')).join('-');
}

/** "Yes, sent": keeps the result as it is now. */
export function SentForm({ id, route, year }: { id: number; route: Route; year: number }) {
  const navigate = useNavigate();
  const submission = useSubmission(id);
  const [day, setDay] = useState(today());
  const [wrong, setWrong] = useState(false);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (day === '' || day > today() || day <= `${year}-12-31`) return setWrong(true);
    submission.mutate({ do: 'send', sent_on: day, route }, { onSuccess: () => navigate(filingLink(id), { state: { fresh: true } }) });
  }
  return (
    <form className="card filing-sent" onSubmit={submit} noValidate>
      <h2>{f.sent.question}</h2>
      <Field htmlFor="sent-on" label={f.sent.date} error={wrong ? f.sent.dateError : undefined}>
        <TextInput
          id="sent-on"
          type="date"
          value={day}
          max={today()}
          aria-invalid={wrong || undefined}
          aria-describedby={wrong ? 'sent-on-err' : undefined}
          onChange={(event) => (setDay(event.target.value), setWrong(false))}
        />
      </Field>
      <Button type="submit" variant="primary" busy={submission.isPending} busyText={f.sent.saving}>
        {f.sent.button}
      </Button>
      {submission.isError && (
        <p className="ui-field-error" role="alert">
          {f.failed}
        </p>
      )}
    </form>
  );
}
