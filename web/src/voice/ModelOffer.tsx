// Said once where the conversation is set up: with a model of the assistant several answers fit into one sentence.

import { useQuery } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { fetchStatus } from '../assistant/api';
import { v } from './texts';

const NAME = 'opensteuer.voice.model-offered';

function wasOffered(): boolean {
  try {
    return localStorage.getItem(NAME) !== null;
  } catch {
    return false;
  }
}

export function ModelOffer({ onLeave }: { onLeave: () => void }) {
  const [before] = useState(wasOffered);
  const status = useQuery({ queryKey: ['assistant'], queryFn: fetchStatus, enabled: !before }).data;
  const offers = !before && status !== undefined && !status.configured && !status.included && status.editable;
  useEffect(() => {
    if (!offers) return;
    try {
      localStorage.setItem(NAME, 'yes');
    } catch {
      // Without storage it is offered again.
    }
  }, [offers]);
  if (!offers) return null;
  return (
    <p className="voice-choose-offer muted">
      {v.model.offer}{' '}
      <Link to="/assistent" onClick={onLeave}>
        {v.model.setUp}
      </Link>
    </p>
  );
}
