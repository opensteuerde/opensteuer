// The person's own AI assistant fills in the return (docs/app/e9-assistants.md), and beside it the ways without one.

import { useQuery } from '@tanstack/react-query';
import { useState, type ReactNode } from 'react';
import { Link } from 'react-router';
import { Title } from '../assistant/setup-parts';
import { useEdition } from '../edition';
import { CopyButton } from '../forms/CopyButton';
import { request } from '../transport';
import { buttonClass, ChoiceGroup, Icon, Status } from '../ui';
import './connect.css';
import { Drawing, type DrawingName } from './Drawing';
import { c, type Assistant } from './texts';

interface Connection {
  /** What an assistant has to start; null where no assistant can. */
  command: string | null;
  links: { cursor: string; vscode: string } | null;
  same_computer: boolean;
  last: { name: string; at: string } | null;
}

async function fetchConnection(): Promise<Connection> {
  const response = await request('/connect');
  if (!response.ok) throw new Error(`connect failed with status ${response.status}`);
  return (await response.json()) as Connection;
}

const EVERY = 3000;
const when = new Intl.DateTimeFormat('de-DE', { dateStyle: 'medium', timeStyle: 'short' });

export function ConnectPage() {
  const [way, setWay] = useState<'assistant' | 'private'>('assistant');
  return (
    <div className="page setup connect">
      <div className="setup-head">
        <Title>{c.title}</Title>
        <p>{c.intro}</p>
      </div>
      <ChoiceGroup variant="list" className="connect-ways" label={c.way} options={c.ways} selected={[way]} onToggle={setWay} />
      {way === 'assistant' ? <Assistants /> : <Private />}
    </div>
  );
}

function Assistants() {
  const edition = useEdition();
  const [chosen, setChosen] = useState<Assistant>('claude');
  const connection = useQuery({ queryKey: ['connect'], queryFn: fetchConnection, enabled: edition === null, staleTime: 0, refetchInterval: EVERY });
  if (edition) return <Hint title={c.notHere.title}>{c.notHere.browser}</Hint>;
  if (!connection.data) return null;
  const { command, links, same_computer, last } = connection.data;
  if (!command || !links) return <Hint title={c.notHere.title}>{c.notHere.server}</Hint>;
  return (
    <>
      {same_computer ? (
        <>
          <section className="connect-part">
            <h2 id="connect-which">{c.which}</h2>
            <ChoiceGroup labelledBy="connect-which" options={c.assistants} selected={[chosen]} onToggle={setChosen} />
          </section>
          {chosen === 'claude' && (
            <>
              <Steps
                name="claude"
                get={
                  <a className={buttonClass('primary')} href="/api/connect/opensteuer.mcpb" download>
                    <Icon name="download" />
                    {c.steps.claude.button}
                  </a>
                }
              />
              <details className="setup-more">
                <summary>
                  {c.terminal}
                  <Icon name="chevron" />
                </summary>
                <p>{c.terminalHint}</p>
                <Command text={`claude mcp add opensteuer -- ${command}`} />
              </details>
            </>
          )}
          {(chosen === 'cursor' || chosen === 'vscode') && (
            <Steps
              name={chosen}
              get={
                <a className={buttonClass('primary')} href={links[chosen]}>
                  {c.steps[chosen].button}
                </a>
              }
            />
          )}
          {chosen === 'other' && <Steps name="other" get={<Command text={command} />} />}
          {chosen === 'chatgpt' && (
            <>
              <Hint title={c.chatgpt.title}>
                {c.chatgpt.text} {c.chatgpt.instead}
              </Hint>
              <Steps name="codex" get={<Command text={`codex mcp add opensteuer -- ${command}`} />} />
              <Link to="/assistent?mit=openai" className={buttonClass()}>
                {c.chatgpt.batzi}
              </Link>
            </>
          )}
        </>
      ) : (
        <Hint title={c.otherDevice.title}>{c.otherDevice.text}</Hint>
      )}
      <State last={last} />
    </>
  );
}

function State({ last }: { last: Connection['last'] }) {
  return (
    <div className="connect-state" role="status">
      {last ? (
        <>
          <Status tone="done">{c.connected(last.name)}</Status>
          <span className="meta">{c.last(when.format(new Date(last.at)))}</span>
          <span className="meta">{c.remove}</span>
        </>
      ) : (
        <Status>{c.waiting}</Status>
      )}
    </div>
  );
}

/** Three steps: get it, allow it, talk to it. */
function Steps({ name, get }: { name: keyof typeof c.sees; get: ReactNode }) {
  const words = c.steps[name];
  // Somebody fills in the year before, in December as in January.
  const year = new Date().getFullYear() - 1;
  const steps: Array<[DrawingName, string, ReactNode]> = [
    ['get', words.get, get],
    ['allow', words.allow, null],
    ['ask', c.steps.ask(year), null],
  ];
  return (
    <>
      <p className="connect-sees">
        <strong>{c.sees[name]}</strong> {c.keeps}
      </p>
      <ol className="connect-steps">
        {steps.map(([drawing, text, action]) => (
          <li key={drawing}>
            <Drawing name={drawing} />
            <p>{text}</p>
            {action}
          </li>
        ))}
      </ol>
    </>
  );
}

function Command({ text }: { text: string }) {
  return (
    <div className="connect-command">
      <code>{text}</code>
      <CopyButton label={c.command} text={text} />
    </div>
  );
}

function Hint({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="setup-help">
      <p>{title}</p>
      <div>{children}</div>
    </section>
  );
}

function Private() {
  return (
    <>
      <p>{c.privateIntro}</p>
      <ul className="connect-private">
        {c.privateWays.map((way) => (
          <li key={way.title}>
            <h2>{way.title}</h2>
            <p>{way.text}</p>
            <Link to={way.to} className={buttonClass()}>
              {way.action}
            </Link>
          </li>
        ))}
      </ul>
    </>
  );
}
