import type { ReactNode } from 'react';

interface Props {
  title?: string;
  /** Right of the title: a link or a button that belongs to the panel. */
  action?: ReactNode;
  tone?: 'plain' | 'subtle';
  className?: string;
  children: ReactNode;
}

export function Panel({ title, action, tone = 'plain', className = '', children }: Props) {
  return (
    // Not a landmark: several panels may carry the same title, e.g. one per case.
    <div className={`ui-panel${tone === 'subtle' ? ' ui-panel--subtle' : ''}${className ? ` ${className}` : ''}`}>
      {(title || action) && (
        <header className="ui-panel-head">
          {title && <h2>{title}</h2>}
          {action}
        </header>
      )}
      {children}
    </div>
  );
}
