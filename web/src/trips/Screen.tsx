import { useEffect, useRef, type FormEvent, type ReactNode } from 'react';
import { Heading } from '../flow/Heading';
import { aboutLine } from '../flow/names';
import type { FieldsStep } from '../plan';
import { Button, TOPIC_THINGS } from '../ui';
import { Hands } from '../voice/Hands';
import { phrases } from '../voice/phrases';
import { tt } from './texts';

interface ScreenProps {
  step: FieldsStep;
  employed: boolean;
  title: string;
  intro?: string;
  tip?: ReactNode;
  onSubmit?: () => void;
  children: ReactNode;
}

/** One screen of the step about trips. A new screen takes the focus: the first field with a keyboard, else the title. */
export function Screen({ step, employed, title, intro, tip, onSubmit, children }: ScreenProps) {
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => {
    const touch = typeof window.matchMedia !== 'function' || window.matchMedia('(pointer: coarse)').matches;
    const target = (touch ? null : form.current?.querySelector<HTMLElement>('[data-autofocus]')) ?? form.current?.querySelector<HTMLElement>('h1');
    target?.focus({ preventScroll: true });
    window.scrollTo?.(0, 0);
  }, []);
  const about = aboutLine(step.about, employed ? 'employment' : 'business');
  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit?.();
  };
  return (
    <form ref={form} className="step trips" onSubmit={submit} noValidate>
      <Heading title={title} about={about} intro={intro} group={step.group} thing={TOPIC_THINGS.travel} tip={tip} />
      <Hands text={phrases.byHand} />
      {children}
    </form>
  );
}

interface ConfirmProps {
  title: string;
  children: ReactNode;
  yes: string;
  busy: boolean;
  onYes: () => void;
  onClose: () => void;
}

export function Confirm({ title, children, yes, busy, onYes, onClose }: ConfirmProps) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);
  return (
    <dialog ref={dialog} className="proposal" aria-labelledby="trips-confirm" onClose={onClose}>
      <h2 id="trips-confirm">{title}</h2>
      <div className="proposal-body">{children}</div>
      <div className="proposal-actions">
        <Button variant="quiet" onClick={onClose}>
          {tt.way.cancel}
        </Button>
        <Button variant="primary" busy={busy} onClick={onYes}>
          {yes}
        </Button>
      </div>
    </dialog>
  );
}
