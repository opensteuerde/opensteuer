/** What stands there when a page breaks: a way on instead of an empty sheet. */
import { Component, type ReactNode } from 'react';
import { t } from '../texts';
import { Button } from '../ui';
import { Brand } from './Brand';
import './crash.css';

export class Crash extends Component<{ children: ReactNode }, { broken: boolean }> {
  override state = { broken: false };

  static getDerivedStateFromError() {
    return { broken: true };
  }

  override render() {
    if (!this.state.broken) return this.props.children;
    return (
      <main className="crash" role="alert">
        <Brand />
        <div>
          <h1 className="question">{t.crash.title}</h1>
          <p>{t.crash.text}</p>
          <Button variant="primary" onClick={() => location.reload()}>
            {t.crash.again}
          </Button>
          {/* Away from a page that breaks every time. */}
          <a href={import.meta.env.BASE_URL}>{t.crash.home}</a>
        </div>
      </main>
    );
  }
}
