// Some steps are quicker by hand: a certificate, a wall of pictures, a page to look at. They stay as they are, Batzi says so,
// and the conversation goes on with the next question.

import { useEffect } from 'react';
import { Mascot } from '../components/Mascot';
import { Button } from '../ui';
import { useVoiceMode } from './mode';
import { v } from './texts';

/** Shown and said while somebody talks with Batzi, else nothing. */
export function Hands({ text }: { text: string }) {
  const mode = useVoiceMode();
  const on = mode?.on === true;
  const speaker = mode?.voice?.speaker;
  const script = mode?.script;
  useEffect(() => {
    if (!on || !script?.fresh(text)) return;
    const over = new AbortController();
    void speaker?.speak(text, over.signal).catch(() => undefined);
    return () => over.abort();
  }, [on, speaker, script, text]);
  if (!on) return null;
  return (
    <div className="voice-hands" role="status">
      <Mascot size={28} />
      <p>{text}</p>
      <Button variant="link" onClick={mode?.stop}>
        {v.type}
      </Button>
    </div>
  );
}
