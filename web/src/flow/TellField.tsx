// One sentence in place of many taps: the field, the arrow in it, and what was understood.

import { useEffect, useId, useState } from 'react';
import { feel } from '../haptics';
import { Button, Icon, TextInput } from '../ui';
import './tell.css';

/** Sentences that were typed but not taken yet; each entry takes its own and says whether something was understood. */
export type Waiting = Set<() => boolean>;

interface Props {
  waiting: Waiting;
  label: string;
  example: string;
  takeLabel: string;
  onTake: (text: string) => { taken: boolean; note: string };
}

export function TellField({ waiting, label, example, takeLabel, onTake }: Props) {
  const [text, setText] = useState('');
  const [note, setNote] = useState('');
  const field = useId();
  const take = () => {
    if (!text.trim()) return false;
    const { taken, note: said } = onTake(text);
    setNote(said);
    if (taken) {
      feel('gain');
      setText('');
    }
    return taken;
  };
  useEffect(() => {
    waiting.add(take);
    return () => void waiting.delete(take);
  });
  return (
    <div className="tell">
      <label htmlFor={field}>{label}</label>
      <div className="tell-row">
        <TextInput
          id={field}
          enterKeyHint="done"
          autoComplete="off"
          placeholder={example}
          value={text}
          onChange={(event) => setText(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== 'Enter') return;
            event.preventDefault();
            take();
          }}
        />
        <Button variant="primary" disabled={!text.trim()} aria-label={takeLabel} onClick={take}>
          <Icon name="next" size={20} />
        </Button>
      </div>
      <p role="status">{note}</p>
    </div>
  );
}
