// The model and the voice the host includes for invited people (docs/app/e5e-browser-edition.md, "Included services"): one
// card names both receivers, and one tap is the yes to both. Whoever wants only one of them says so with the other button.

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useState } from 'react';
import { INCLUDED, includeVoice, mayInclude } from '../voice/choice';
import type { SpeechStatus } from '../voice/provider';
import { chooseSpeech, fetchSpeech, SpeechError } from '../voice/server';
import { Button, Icon } from '../ui';
import { agreeTo, AssistantError, choose, fetchStatus, type Status } from './api';
import './assistant.css';
import { texts } from './texts';

const i = texts.included;
type Service = 'model' | 'speech';

/** Whether the host has a model for this person that is not on, and nobody decided against it. */
export const offersModel = (status: Status | undefined): boolean =>
  status?.included != null && !status.configured && (status.included.new || status.reason === 'new_receiver');

interface Props {
  /** What the place is about: a yes to this alone is possible, the other one comes along if it is offered. */
  first: Service;
  begins?: boolean;
  onDone: () => void;
}

export function IncludedOffer({ first, begins = false, onDone }: Props) {
  const client = useQueryClient();
  const [seesCase, setSeesCase] = useState(false);
  const model = useQuery({ queryKey: ['assistant'], queryFn: fetchStatus });
  const speech = useQuery({ queryKey: ['speech'], queryFn: fetchSpeech, staleTime: 0 });
  const voice = speech.data?.providers[INCLUDED];
  // In the settings somebody may come back to it, whatever was chosen before.
  const wanted = first === 'model' ? !(model.data?.configured && model.data.provider === INCLUDED) : offersModel(model.data);
  const operators: Partial<Record<Service, string>> = {
    model: wanted ? model.data?.included?.operator : undefined,
    speech: mayInclude(speech.data ?? null) ? voice?.operator : undefined,
  };

  const save = useMutation({
    mutationFn: async (services: Service[]) => {
      const now: { assistant?: Status; speech?: SpeechStatus } = {};
      for (const service of services) {
        if (service === 'model') {
          now.assistant = await choose({ provider: INCLUDED, url: '', model: '' });
          // Asked here because whole sentences need it; the yes for private topics stays in the settings.
          if (seesCase) now.assistant = await agreeTo(true, false);
        } else {
          now.speech = await chooseSpeech(INCLUDED, { listen: true, speak: true, agreed: true, voice: voice?.voice });
          includeVoice(operators.speech!);
        }
      }
      return now;
    },
    // Only when all is done: the pages change with it, and an error would be gone with this card.
    onSuccess(now) {
      if (now.assistant) client.setQueryData(['assistant'], now.assistant);
      if (now.speech) client.setQueryData(['speech'], now.speech);
      onDone();
    },
  });
  if (model.isPending || speech.isPending) return <p className="muted">{texts.setup.loading}</p>;

  const offered = ([first, first === 'model' ? 'speech' : 'model'] as const).filter((service) => operators[service]);
  if (offered.length === 0) return null;
  const { error } = save;
  const code = error instanceof AssistantError ? error.code : error instanceof SpeechError ? error.message : '';
  return (
    <section className="included" aria-label={i.title}>
      <p className="included-title">
        <strong>{i.title}</strong> <span>{i.free}</span>
      </p>
      <ul>
        {offered.map((service) => (
          <li key={service}>
            <Icon name={service === 'model' ? 'help' : 'speak'} size={20} />
            <div>
              <p>
                <strong>{operators[service]}</strong> {i.goes[service]}
              </p>
              <p className="muted">{i.more[service]}</p>
            </div>
          </li>
        ))}
      </ul>
      {operators.model && (
        <label className="included-case">
          <span>
            <strong>{i.seesCase}</strong>
            <span className="muted">{i.seesCaseMore(operators.model)}</span>
          </span>
          <input type="checkbox" role="switch" checked={seesCase} onChange={(event) => setSeesCase(event.target.checked)} />
        </label>
      )}
      {error && (
        <p className="ui-field-error" role="alert">
          {i.errors[code ?? ''] ?? texts.failed}
        </p>
      )}
      <div className="included-actions">
        <Button variant="primary" busy={save.isPending} busyText={texts.setup.loading} onClick={() => save.mutate(offered)}>
          {begins ? i.begin : i.agree}
        </Button>
        {offered.length > 1 && (
          <Button variant="quiet" disabled={save.isPending} onClick={() => save.mutate([first])}>
            {i.only[first]}
          </Button>
        )}
      </div>
    </section>
  );
}
