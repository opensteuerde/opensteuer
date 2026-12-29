import { useEffect, useRef, type ReactNode } from 'react';
import { Link } from 'react-router';
import { Button, buttonClass, Icon } from '../ui';
import { feel } from '../haptics';
import { t } from '../texts';

/**
 * The end of the form. On a phone it sticks to the bottom and stays above the on-screen keyboard:
 * where the browser does not shrink the layout for it (iOS), the covered height is handed to CSS.
 */
export function ActionBar({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const view = window.visualViewport;
    if (!view) return;
    const update = () => ref.current?.style.setProperty('--keyboard', `${Math.max(0, window.innerHeight - view.height - view.offsetTop)}px`);
    view.addEventListener('resize', update);
    view.addEventListener('scroll', update);
    return () => {
      view.removeEventListener('resize', update);
      view.removeEventListener('scroll', update);
    };
  }, []);
  return (
    <div className="actions" ref={ref}>
      {children}
    </div>
  );
}

/** The way to the step before; on a phone the arrow alone stands beside the main button. */
export function BackLink({ to }: { to: string }) {
  return (
    <Link to={to} className={buttonClass('quiet', 'back')}>
      <Icon name="back" />
      <span className="back-word">{t.step.back}</span>
    </Link>
  );
}

/** The main button of a step. */
/** `quiet`: going on without an answer is possible, but not what the page asks for. */
export function SubmitButton({ busy, disabled, quiet = false, children }: { busy: boolean; disabled?: boolean; quiet?: boolean; children: string }) {
  return (
    <Button type="submit" variant={quiet ? 'secondary' : 'primary'} className="primary" busy={busy} disabled={disabled} busyText={t.step.saving}>
      {children}
    </Button>
  );
}

/** After a failed submit: put the cursor where something is missing. */
export function focusInvalid(form: HTMLElement | null) {
  feel('wrong');
  requestAnimationFrame(() => {
    const target = form?.querySelector<HTMLElement>('[aria-invalid="true"], [data-invalid] input, [data-invalid] button');
    target?.focus({ preventScroll: true });
    target?.closest('.ui-field')?.scrollIntoView?.({ block: 'center' });
  });
}
