/** The questionnaire of a return that was sent: changing answers is asked first. */
import { Link } from 'react-router';
import { formatDate } from '../dashboard/model';
import type { SubmissionNote } from '../types';
import { Button, buttonClass } from '../ui';
import { useSubmission } from './api';
import { filingLink, Screen } from './parts';
import { f } from './texts';

export function Locked({ id, sent }: { id: number; sent: SubmissionNote }) {
  const submission = useSubmission(id);
  return (
    <Screen title={f.locked.title} thing="stamp">
      <p>{f.locked.text(formatDate(sent.sent_on))}</p>
      <div className="filing-next">
        <Link to={filingLink(id)} className={buttonClass('primary')}>
          {f.locked.status}
        </Link>
        <Button busy={submission.isPending} onClick={() => submission.mutate({ do: 'reopen' })}>
          {f.locked.change}
        </Button>
      </div>
      {submission.isError && (
        <p className="ui-field-error" role="alert">
          {f.failed}
        </p>
      )}
    </Screen>
  );
}
