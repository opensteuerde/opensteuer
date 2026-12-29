import { useState } from 'react';
import { useStore } from '../../hooks';
import type { Changes } from '../../types';
import { Button, Status } from '../../ui';
import { texts } from '../texts';

interface Props {
  caseId: number;
  facts: NonNullable<Changes['facts']>;
  disabled?: boolean;
  onStored?: () => void;
}

/** The button that stores proposed answers; nothing is stored before. */
export function Accept({ caseId, facts, disabled, onStored }: Props) {
  const store = useStore();
  const wanted = JSON.stringify(facts);
  const [state, setState] = useState<{ of: string; is: 'saving' | 'done' | 'failed' } | null>(null);
  // Another value is another proposal.
  const now = state?.of === wanted ? state.is : 'open';
  const accept = async () => {
    setState({ of: wanted, is: 'saving' });
    try {
      await store(caseId, { facts });
      setState({ of: wanted, is: 'done' });
      onStored?.();
    } catch {
      setState({ of: wanted, is: 'failed' });
    }
  };
  if (now === 'done') {
    return (
      <p role="status">
        <Status tone="done">{texts.accepted}</Status>
      </p>
    );
  }
  return (
    <>
      <Button variant="primary" disabled={disabled} busy={now === 'saving'} onClick={() => void accept()}>
        {texts.accept}
      </Button>
      {now === 'failed' && (
        <p className="ui-field-error" role="alert">
          {texts.notAccepted}
        </p>
      )}
    </>
  );
}
