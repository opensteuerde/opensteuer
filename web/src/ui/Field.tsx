import type { ComponentProps, FocusEvent, ReactNode } from 'react';
import { groupedAmount, retype } from './typing';

interface FieldProps {
  /** id of the control; the label points at it. Leave out for a group of buttons. */
  htmlFor?: string;
  /** id of the label, to name a group of buttons. */
  labelId?: string;
  label: ReactNode;
  /** Short line below the label, always visible. */
  hint?: ReactNode;
  error?: string;
  /** Beside the label, e.g. a help toggle. */
  action?: ReactNode;
  className?: string;
  children: ReactNode;
}

export function Field({ htmlFor, labelId, label, hint, error, action, className = '', children }: FieldProps) {
  return (
    <div className={`ui-field${className ? ` ${className}` : ''}`} data-invalid={error ? true : undefined}>
      <div className="ui-field-head">
        {htmlFor ? (
          <label htmlFor={htmlFor} id={labelId} className="ui-field-label">
            {label}
          </label>
        ) : (
          <span id={labelId} className="ui-field-label">
            {label}
          </span>
        )}
        {action}
      </div>
      {children}
      {hint && <p className="ui-field-hint">{hint}</p>}
      {error && (
        <p id={htmlFor ? `${htmlFor}-err` : undefined} role="alert" className="ui-field-error">
          {error}
        </p>
      )}
    </div>
  );
}

/** A text input, optionally with a unit such as the euro sign; amounts are set right in tabular figures. */
export function TextInput({ unit, className = '', ...rest }: ComponentProps<'input'> & { unit?: string }) {
  if (!unit) return <input type="text" {...rest} className={`ui-input${className ? ` ${className}` : ''}`} />;
  const { onBlur } = rest;
  const sort = (event: FocusEvent<HTMLInputElement>) => {
    const grouped = unit === '€' ? groupedAmount(event.target.value) : null;
    if (grouped !== null) retype(event.target, grouped);
    onBlur?.(event);
  };
  return (
    <span className="ui-input-wrap">
      <input type="text" {...rest} onBlur={sort} className={`ui-input ui-input--amount${className ? ` ${className}` : ''}`} />
      <span className="ui-input-unit" aria-hidden="true">
        {unit}
      </span>
    </span>
  );
}
