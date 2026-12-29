import { useRef, type ButtonHTMLAttributes, type ReactNode } from 'react';

export type ButtonVariant = 'primary' | 'secondary' | 'quiet' | 'link';

/** The classes of a button, for links that look like one. */
export function buttonClass(variant: ButtonVariant = 'secondary', extra = ''): string {
  return `ui-button ui-button--${variant}${extra ? ` ${extra}` : ''}`;
}

interface Props extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  /** Saving: the words stay as they were, a spinner shows progress and presses are ignored. */
  busy?: boolean;
  /** Read out while busy. */
  busyText?: string;
  children: ReactNode;
}

export function Button({ variant = 'secondary', busy = false, busyText, disabled, className = '', children, type = 'button', ...rest }: Props) {
  const words = useRef(children);
  if (!busy) words.current = children;
  return (
    <button {...rest} type={type} className={buttonClass(variant, className)} disabled={disabled || busy} aria-busy={busy || undefined}>
      {words.current}
      {busy && <span className="ui-spinner" aria-hidden="true" />}
      {busyText !== undefined && (
        <span className="sr-only" role="status">
          {busy ? busyText : ''}
        </span>
      )}
    </button>
  );
}
