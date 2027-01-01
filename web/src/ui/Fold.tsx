import type { DetailsHTMLAttributes, ReactNode } from 'react';
import { Icon } from './Icon';

interface Props extends DetailsHTMLAttributes<HTMLDetailsElement> {
  label: ReactNode;
  /** What is in it, so that nobody has to open it to find out. */
  hint?: ReactNode;
  /** In front of the label. */
  picture?: ReactNode;
  /** An amount or a count at the end of the row. */
  value?: ReactNode;
  /** A row of a card that is already there, in place of a card of its own. */
  inside?: boolean;
}

/** The only way to fold something (docs/app/design.md, "Folded"): for long lists. A short line stands on the page right away. */
export function Fold({ label, hint, picture, value, inside = false, className = '', children, ...rest }: Props) {
  return (
    <details className={`fold${inside ? ' fold--inside' : ''}${className ? ` ${className}` : ''}`} {...rest}>
      <summary>
        {picture}
        <span className="fold-words">
          <span className="fold-label">{label}</span>
          {hint && <span className="fold-hint">{hint}</span>}
        </span>
        {value !== undefined && <span className="fold-value number">{value}</span>}
        <Icon name="chevron" size={20} />
      </summary>
      <div className="fold-body">{children}</div>
    </details>
  );
}
