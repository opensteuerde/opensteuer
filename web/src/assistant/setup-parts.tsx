// What the screens of the settings page share: heading, error and the two buttons at the end.

import { useRef } from 'react';
import { useEdition } from '../edition';
import { Button, Icon } from '../ui';
import { AssistantError } from './api';
import { texts } from './texts';

const s = texts.setup;
const errorText = (code: string | null, inBrowser: boolean) => (code && ((inBrowser && s.inBrowser.errors[code]) || s.errors[code])) || s.failed;
export const codeOf = (failure: unknown) => (failure instanceof AssistantError ? failure.code : null);

/** The heading of a screen; it takes the focus when the screen changes, not when the page opens. */
export function Title({ children }: { children: string }) {
  const focus = (heading: HTMLHeadingElement | null) => {
    if (heading && document.activeElement === document.body) heading.focus();
  };
  const once = useRef(focus);
  return (
    <h1 className="question" tabIndex={-1} ref={once.current}>
      {children}
    </h1>
  );
}

export function Problem({ code }: { code: string | null }) {
  const edition = useEdition();
  return (
    <p className="ui-field-error" role="alert">
      {errorText(code, edition !== null)}
    </p>
  );
}

export function Actions({ back, busy, children }: { back: () => void; busy: boolean; children: string }) {
  return (
    <div className="setup-actions">
      <Button variant="quiet" onClick={back}>
        <Icon name="back" />
        {s.back}
      </Button>
      <Button type="submit" variant="primary" busy={busy} busyText={s.loading}>
        {children}
      </Button>
    </div>
  );
}
