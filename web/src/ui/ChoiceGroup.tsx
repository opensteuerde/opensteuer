import type { KeyboardEvent, ReactNode } from 'react';
import { Icon } from './Icon';

export interface Choice<T> {
  value: T;
  label: string;
  /** Accessible name when the label is only a code. */
  name?: string;
  hint?: string;
  icon?: ReactNode;
}

interface Props<T> {
  options: Choice<T>[];
  /** The chosen values; a single choice is a list of at most one. */
  selected: T[];
  onToggle: (value: T) => void;
  /** `tiles`: tick everything that applies; `list`: one of several longer answers; `segments`: one of a few short ones. */
  variant?: 'segments' | 'tiles' | 'list';
  labelledBy?: string;
  label?: string;
  disabled?: boolean;
  autoFocusFirst?: boolean;
  className?: string;
  /** Extra buttons that belong to the same group, such as "none of these". */
  children?: ReactNode;
}

/** Arrow keys walk through the buttons of a group; Tab still reaches each of them. */
function arrows(event: KeyboardEvent<HTMLDivElement>) {
  const step = event.key === 'ArrowRight' || event.key === 'ArrowDown' ? 1 : event.key === 'ArrowLeft' || event.key === 'ArrowUp' ? -1 : 0;
  if (step === 0) return;
  const buttons = [...event.currentTarget.querySelectorAll<HTMLButtonElement>('button:not(:disabled)')];
  const at = buttons.indexOf(document.activeElement as HTMLButtonElement);
  if (at < 0) return;
  event.preventDefault();
  buttons[(at + step + buttons.length) % buttons.length]?.focus();
}

/** The box or circle in front of a row; aria-pressed on the button carries the state. */
export function Mark() {
  return (
    <span className="ui-mark">
      <Icon name="check" />
    </span>
  );
}

export function ChoiceGroup<T>({ options, selected, onToggle, variant = 'segments', labelledBy, label, disabled, autoFocusFirst, className = '', children }: Props<T>) {
  return (
    <div className={`ui-choices ui-choices--${variant}${className ? ` ${className}` : ''}`} role="group" aria-labelledby={labelledBy} aria-label={label} onKeyDown={arrows}>
      {options.map((o, i) => (
        <button
          key={String(o.value)}
          type="button"
          className="ui-choice"
          aria-pressed={selected.includes(o.value)}
          aria-label={o.name}
          disabled={disabled}
          data-autofocus={autoFocusFirst && i === 0 ? '' : undefined}
          onClick={() => onToggle(o.value)}
        >
          {variant === 'list' && <Mark />}
          {o.icon}
          {variant === 'tiles' && <Mark />}
          <span className="ui-choice-label">{o.label}</span>
          {o.hint && <span className="ui-choice-hint">{o.hint}</span>}
        </button>
      ))}
      {children}
    </div>
  );
}
