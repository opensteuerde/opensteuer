// Who listens and who speaks: one suggested way with one button, and behind a link the whole choice, built from what the
// adapters say about themselves. Whoever is somewhere else is named and needs a yes (ADR-0007).

import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useState, type FormEvent } from 'react';
import { IncludedOffer } from '../assistant/Included';
import { useEdition } from '../edition';
import { Button, ChoiceGroup, Field, TextInput } from '../ui';
import { adapterOf, findWays, HOME, isGone, keepChoice, mayInclude, readChoice, suggestWay, type Ways } from './choice';
import type { Adapter, Role } from './provider';
import { ADAPTERS, DEVICE } from './providers';
import { chooseSpeech, forgetSpeech, SpeechError } from './server';
import { v } from './texts';
import './voice.css';

const s = v.setup;
const ROLES: Role[] = ['listen', 'speak'];
type Picks = Record<Role, string>;
type Entered = { key?: string; address?: string; voice?: string; own?: boolean };

const hintOf = (adapter: Adapter, role: Role, ways: Ways) => {
  if (ways.states[adapter.id]?.[role] === 'download') return s.download;
  const hint = adapter.hint[role];
  return typeof hint === 'string' ? hint : hint();
};
/** What the host includes comes first and is the only one that is recommended then. */
const byHost = (adapter: Adapter) => adapter.needs === 'host';

function optionsOf(role: Role, ways: Ways, fromPage: boolean) {
  const here = ADAPTERS.filter((adapter) => adapter.can[role] && (!fromPage || adapter.can.browserEdition) && (ways.states[adapter.id]?.[role] ?? 'none') !== 'none');
  const first = here.filter(byHost);
  return [...first, ...here.filter((adapter) => !byHost(adapter))].map((adapter) => {
    const hint = hintOf(adapter, role, ways);
    return { value: adapter.id, label: adapter.name, hint: first.length > 0 && !byHost(adapter) ? hint.replace(/^Empfohlen\. /, '') : hint };
  });
}

interface Props {
  /** Starts the interview; without it this is the page of the settings. */
  onReady?: () => void;
  onCancel?: () => void;
  /** The yes was taken back: whoever listens has to stop now. */
  onRevoked?: () => void;
}

export function Setup(props: Props) {
  const client = useQueryClient();
  const ways = useQuery({ queryKey: ['voice'], queryFn: findWays, staleTime: 0, gcTime: 0 });
  /** Something else than what the host includes. */
  const [other, setOther] = useState(false);
  if (!ways.data) return <p className="voice-choose-body muted">{s.loading}</p>;
  const onStored = () => client.invalidateQueries({ queryKey: ['voice'] });
  if (mayInclude(ways.data.status) && !other) {
    const { onReady, onCancel } = props;
    return (
      <div className="voice-choose-form">
        <div className="voice-choose-body">
          <p className="muted">{s.intro}</p>
          <IncludedOffer first="speech" begins={onReady !== undefined} onDone={onReady ?? (() => void onStored())} />
          <div className="voice-included-other">
            <Button variant="link" onClick={() => setOther(true)}>
              {s.other}
            </Button>
            {onCancel && (
              <Button variant="quiet" onClick={onCancel}>
                {s.cancel}
              </Button>
            )}
          </div>
        </div>
      </div>
    );
  }
  return <Form key={ways.dataUpdatedAt} ways={ways.data} {...props} opened={other} onStored={onStored} />;
}

let lastNote: string | null = null;

/** Below the fields an error would be out of sight in a small window, or behind the buttons. Not inline, or every letter typed would scroll again. */
const intoView = (line: HTMLElement | null) => line?.scrollIntoView?.({ block: 'center' });

function Form({ ways, opened, onReady, onCancel, onRevoked, onStored }: Props & { ways: Ways; opened: boolean; onStored: () => Promise<void> }) {
  const id = useId();
  const fromPage = useEdition() !== null;
  const [way] = useState(() => suggestWay(ways));
  const [picks, setPicks] = useState<Picks>({ listen: way.listen, speak: way.speak });
  const [entered, setEntered] = useState<Partial<Record<string, Entered>>>({});

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // Survives the reload of the choice after saving.
  const [note] = useState(() => {
    const now = lastNote;
    lastNote = null;
    return now;
  });
  const options = { listen: optionsOf('listen', ways, fromPage), speak: optionsOf('speak', ways, fromPage) };
  const [open, setOpen] = useState(opened);
  const chosen = [...new Set([picks.listen, picks.speak])].map(adapterOf).filter((adapter) => adapter !== undefined);

  const stored = (adapter: Adapter) => ways.status?.providers[adapter.id];
  const voiceOf = (adapter: Adapter) => entered[adapter.id]?.voice ?? (stored(adapter)?.voice || adapter.fields?.voice?.offered?.[0]?.value || '');
  /** A voice that is not one of the offered ones is entered by its id. */
  const own = (adapter: Adapter) => {
    const offered = adapter.fields?.voice?.offered;
    if (byHost(adapter)) return false;
    return !offered || (entered[adapter.id]?.own ?? !offered.some(({ value }) => value === voiceOf(adapter)));
  };
  const addressOf = (adapter: Adapter) => (entered[adapter.id]?.address ?? stored(adapter)?.operator ?? stored(adapter)?.url ?? '').trim();
  const rolesOf = (adapter: Adapter) => ROLES.filter((role) => picks[role] === adapter.id);
  const outside = chosen.flatMap((adapter) => {
    const receiver = adapter.receiver(addressOf(adapter));
    return receiver.local ? [] : [{ adapter, name: receiver.name }];
  });

  /** A yes that was given for the same receiver still counts. */
  const [agreed, setAgreed] = useState<Partial<Record<string, boolean>>>(() => Object.fromEntries(outside.map(({ adapter, name }) => [adapter.id, way.agreed[adapter.id] === name])));
  const [sensitive, setSensitive] = useState(way.sensitive);
  const asked = open ? outside : outside.filter(({ adapter, name }) => way.agreed[adapter.id] !== name);

  async function store() {
    if (outside.some(({ adapter }) => !agreed[adapter.id])) throw new SpeechError('not_agreed');
    for (const adapter of chosen) {
      const roles = rolesOf(adapter);
      if (roles.some((role) => ways.states[adapter.id]?.[role] === 'download') && !(await adapter.prepare?.())) throw new SpeechError('download');
      if (adapter.needs === 'nothing') continue;
      const { key } = entered[adapter.id] ?? {};
      await chooseSpeech(adapter.id, {
        listen: roles.includes('listen'),
        speak: roles.includes('speak'),
        agreed: agreed[adapter.id] ?? false,
        ...(key?.trim() && { key: key.trim() }),
        ...(adapter.fields?.address && { url: addressOf(adapter) }),
        voice: voiceOf(adapter).trim(),
      });
    }
    keepChoice({ ...picks, agreed: Object.fromEntries(outside.map(({ adapter, name }) => [adapter.id, name])), sensitive });
  }

  async function run(work: () => Promise<void>, after: () => void) {
    setBusy(true);
    setError(null);
    try {
      await work();
      after();
    } catch (failure) {
      setError(failure instanceof SpeechError ? failure.message : '');
      // A key or an address may have to be entered again.
      if (chosen.some((adapter) => adapter.needs !== 'nothing')) setOpen(true);
      setBusy(false);
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (busy) return;
    void run(store, () => {
      if (onReady) return onReady();
      lastNote = s.saved;
      void onStored();
    });
  };
  const known = ADAPTERS.filter((adapter) => stored(adapter)?.has_key || stored(adapter)?.host);
  const revocable = known.length > 0 || Object.keys(readChoice().agreed).length > 0;
  const revoke = () =>
    void run(
      async () => {
        // First of all it stops here, whatever the server answers.
        keepChoice(HOME);
        onRevoked?.();
        for (const adapter of known) await forgetSpeech(adapter.id);
      },
      () => {
        lastNote = s.revoked;
        void onStored();
      },
    );
  const enter = (adapter: Adapter, change: Entered) => setEntered({ ...entered, [adapter.id]: { ...entered[adapter.id], ...change } });

  const canListen = options.listen.length > 0;
  const suggested = picks.listen !== '';
  const reads = options.speak.some(({ value }) => value === picks.speak) ? adapterOf(picks.speak) : undefined;
  return (
    <form className="voice-choose-form" onSubmit={submit} noValidate>
      <div className="voice-choose-body">
        <p className="muted">{s.intro}</p>
        {isGone(ways) && <p role="status">{s.gone}</p>}
        {!open && (
          <p>
            {suggested ? s.way(adapterOf(picks.listen)?.name ?? '', reads?.name ?? null) : s.none}
            {ways.states[picks.listen]?.listen === 'download' ? ` ${s.pack}` : picks.listen === DEVICE.id && ` ${s.stays}`}
          </p>
        )}
        {canListen &&
          open &&
          ROLES.filter((role) => options[role].length > 0).map((role) => (
            <Field key={role} labelId={`${id}-${role}`} label={s.roles[role]}>
              <ChoiceGroup
                variant="list"
                labelledBy={`${id}-${role}`}
                options={options[role]}
                selected={[picks[role]]}
                onToggle={(next) => {
                  setPicks({ ...picks, [role]: next });
                  // The yes names what goes out, and that has changed.
                  setAgreed({});
                  setSensitive(false);
                  setError(null);
                }}
              />
            </Field>
          ))}
        {open &&
          chosen.map((adapter) => {
            const { key, address, voice } = adapter.fields ?? {};
            const field = `${id}-${adapter.id}`;
            return (
              <div key={adapter.id} className="voice-fields">
                {address && (
                  <Field htmlFor={`${field}-address`} label={address.label} hint={address.hint}>
                    <TextInput
                      id={`${field}-address`}
                      type="url"
                      autoComplete="off"
                      spellCheck={false}
                      value={entered[adapter.id]?.address ?? stored(adapter)?.url ?? ''}
                      onChange={(e) => {
                        enter(adapter, { address: e.target.value });
                        setAgreed({ ...agreed, [adapter.id]: false });
                      }}
                    />
                  </Field>
                )}
                {key && (
                  <Field htmlFor={`${field}-key`} label={key.label} hint={stored(adapter)?.has_key ? s.keyKept : key.hint}>
                    <TextInput id={`${field}-key`} type="password" autoComplete="off" spellCheck={false} value={entered[adapter.id]?.key ?? ''} onChange={(e) => enter(adapter, { key: e.target.value })} />
                  </Field>
                )}
                {voice?.offered && picks.speak === adapter.id && (
                  <Field labelId={`${field}-voices`} label={s.voices}>
                    <ChoiceGroup
                      variant="list"
                      labelledBy={`${field}-voices`}
                      options={byHost(adapter) ? voice.offered : [...voice.offered, { value: '', label: voice.label, hint: voice.hint }]}
                      selected={[own(adapter) ? '' : voiceOf(adapter)]}
                      onToggle={(next) => enter(adapter, { voice: next, own: next === '' })}
                    />
                  </Field>
                )}
                {voice && picks.speak === adapter.id && own(adapter) && (
                  <Field htmlFor={`${field}-voice`} label={voice.label} hint={voice.hint}>
                    <TextInput id={`${field}-voice`} autoComplete="off" spellCheck={false} value={voiceOf(adapter)} onChange={(e) => enter(adapter, { voice: e.target.value })} />
                  </Field>
                )}
                {adapter.price && (
                  <p className="muted voice-price">
                    {rolesOf(adapter).map((role) => adapter.price?.[role]).join(' ')}{' '}
                    <a href={adapter.price.source} target="_blank" rel="noreferrer">
                      {s.priceRead(adapter.price.read)}
                    </a>
                  </p>
                )}
              </div>
            );
          })}
        {asked.length > 0 && (
          <div className="voice-consent">
            {asked.map(({ adapter, name }) => {
              const roles = rolesOf(adapter);
              const agree = roles.length > 1 ? s.agree.both : s.agree[roles[0] as Role];
              return <Tick key={adapter.id} label={agree(name)} hint={adapter.consent?.note ?? ''} checked={agreed[adapter.id] ?? false} onChange={(yes) => setAgreed({ ...agreed, [adapter.id]: yes })} />;
            })}
            {open && outside.every(({ adapter }) => agreed[adapter.id]) && <Tick label={s.sensitive} hint={s.sensitiveHint} checked={sensitive} onChange={setSensitive} />}
          </div>
        )}
        {canListen && !open && [options.listen, options.speak].some((list) => list.some(({ value }) => value !== DEVICE.id)) && (
          <Button variant="link" className="voice-other" onClick={() => setOpen(true)}>
            {s.other}
          </Button>
        )}
        {(open || !onReady) && revocable && (
          <Button variant="link" className="voice-other" disabled={busy} onClick={revoke}>
            {s.revoke}
          </Button>
        )}
        {error !== null && (
          <p ref={intoView} className="ui-field-error" role="alert">
            {(fromPage && error === 'unreachable' ? s.unreachablePage : s.errors[error]) ?? s.failed}
          </p>
        )}
        <p className="voice-choose-note" role="status">
          {note}
        </p>
      </div>
      <div className="voice-choose-actions">
        {onCancel && (
          <Button variant="quiet" onClick={onCancel}>
            {s.cancel}
          </Button>
        )}
        {suggested && (
          <Button type="submit" variant="primary" busy={busy} busyText={s.loading}>
            {!onReady ? s.save : ways.states[picks.listen]?.listen === 'download' ? s.beginDownload : s.begin}
          </Button>
        )}
      </div>
    </form>
  );
}

function Tick({ label, hint, checked, onChange }: { label: string; hint: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="voice-tick">
      <input type="checkbox" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      <span>
        <strong>{label}</strong>
        <span className="muted">{hint}</span>
      </span>
    </label>
  );
}
