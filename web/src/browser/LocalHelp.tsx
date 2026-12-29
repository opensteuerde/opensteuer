/** What to do when no language model answers on this computer: start it, and let this page ask it. */
import { useId, useState } from 'react';
import { CopyButton } from '../forms/CopyButton';
import { ChoiceGroup } from '../ui';
import { b } from './texts';

const h = b.localHelp;
type System = keyof typeof h.systems;

/** How Ollama is told which pages may ask it: docs.ollama.com/faq, "How can I allow additional web origins to access Ollama?" */
const COMMANDS: Record<System, (origin: string) => string> = {
  windows: (origin) => `setx OLLAMA_ORIGINS "${origin}"`,
  mac: (origin) => `launchctl setenv OLLAMA_ORIGINS "${origin}"`,
  linux: (origin) => `[Service]\nEnvironment="OLLAMA_ORIGINS=${origin}"`,
};

const systemHere = (): System => (/Mac/.test(navigator.userAgent) ? 'mac' : /Windows/.test(navigator.userAgent) ? 'windows' : 'linux');
/** iPads call themselves Macs; no Mac has a touch screen. */
export const isPhone = () => /Android|iPhone|iPad|Mobile/.test(navigator.userAgent) || (/Mac/.test(navigator.userAgent) && navigator.maxTouchPoints > 1);
const safari = () => /^((?!chrome|chromium|android|crios|fxios|edg).)*safari/i.test(navigator.userAgent);

export function LocalHelp() {
  const [system, setSystem] = useState(systemHere);
  const id = useId();
  const command = COMMANDS[system](location.origin);
  return (
    <div className="setup-help" role="alert">
      <p>{h.title}</p>
      {safari() && location.protocol === 'https:' ? (
        <span>{h.safari}</span>
      ) : (
        <>
          <ol aria-label={h.title}>
            <li>
              {h.start}{' '}
              <a href={h.downloadUrl} target="_blank" rel="noreferrer">
                {h.download}
              </a>
            </li>
            <li>
              <span id={id}>{h.allow}</span>
              <div className="local-allow">
                <ChoiceGroup
                  label={h.system}
                  options={(Object.keys(h.systems) as System[]).map((value) => ({ value, label: h.systems[value][0]! }))}
                  selected={[system]}
                  onToggle={setSystem}
                />
                <span>{h.systems[system][1]}</span>
                <div className="local-command">
                  <code>{command}</code>
                  <CopyButton label={h.command} text={command} />
                </div>
              </div>
            </li>
            <li>{h.restart}</li>
          </ol>
          <span className="muted">{h.studio}</span>
        </>
      )}
    </div>
  );
}
