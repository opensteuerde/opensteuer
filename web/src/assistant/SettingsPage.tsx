// Who helps Batzi: one decision per screen, first the provider, then its key or address, then the model.

import { PageWaiting } from '../components/PageWaiting';
import { Failed } from '../components/Failed';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useId, useState, type FormEvent } from 'react';
import { Link, useSearchParams } from 'react-router';
import { c } from '../connect/texts';
import { CONNECT_PATH, useEdition } from '../edition';
import { t } from '../texts';
import { Button, buttonClass, ChoiceGroup, Field, Fold, Icon, Points, Status as State, TextInput } from '../ui';
import { Setup as VoiceSetup } from '../voice/Setup';
import { v } from '../voice/texts';
import { agreeTo, AssistantError, check, choose, detect, fetchModels, fetchStatus, LINKED, type Draft, type Model, type ProviderName, type Status } from './api';
import './assistant.css';
import { IncludedOffer } from './Included';
import { Actions, codeOf, Problem, Title } from './setup-parts';
import { texts } from './texts';

const s = texts.setup;
type Screen = { at: 'overview' } | { at: 'provider' } | { at: 'connect'; provider: ProviderName } | { at: 'model'; draft: Draft; models: Model[] };

export function SettingsPage() {
  const client = useQueryClient();
  const status = useQuery({ queryKey: ['assistant'], queryFn: fetchStatus, staleTime: 0 });
  const edition = useEdition();
  const [asked] = useSearchParams();
  const [wanted, setScreen] = useState<Screen>(() => {
    const provider = asked.get('mit') as ProviderName;
    return LINKED.includes(provider) ? { at: 'connect', provider } : { at: 'overview' };
  });
  /** Who listens is only looked up when somebody wants to know. */
  const [speech, setSpeech] = useState(false);
  const keep = (next: Status) => client.setQueryData(['assistant'], next);
  if (status.isError) return <Failed />;
  if (!status.data) return <PageWaiting />;
  const now = status.data;
  const screen: Screen = now.editable ? wanted : { at: 'overview' };
  const toProviders = () => setScreen({ at: 'provider' });
  const voice = now.editable && screen.at === 'overview' && (
    <section className="setup-card" aria-labelledby="setup-voice">
      <h2 id="setup-voice">{v.setup.page}</h2>
      {speech ? (
        <VoiceSetup />
      ) : (
        <>
          <p className="muted">{v.setup.pageHint}</p>
          <Button className="voice-open" onClick={() => setSpeech(true)}>
            <Icon name="speak" size={20} />
            {v.setup.open}
          </Button>
        </>
      )}
    </section>
  );
  return (
    <div className="page setup">
      {screen.at === 'connect' ? (
        screen.provider === 'local' ? (
          <Local onBack={toProviders} onFound={(url, models) => setScreen({ at: 'model', draft: { provider: 'local', url }, models })} />
        ) : (
          <Connect status={now} provider={screen.provider} onBack={toProviders} onFound={(draft, models) => setScreen({ at: 'model', draft, models })} />
        )
      ) : screen.at === 'model' ? (
        <ChooseModel
          draft={screen.draft}
          models={screen.models}
          chosen={now.provider === screen.draft.provider ? now.model : ''}
          onBack={() => setScreen({ at: 'connect', provider: screen.draft.provider })}
          onSaved={(next) => {
            keep(next);
            setScreen({ at: 'overview' });
          }}
        />
      ) : now.configured && screen.at === 'overview' ? (
        <Ready status={now} onChange={toProviders} onStatus={keep} />
      ) : now.editable ? (
        <ChooseProvider
          status={now}
          onChosen={(provider) => setScreen(['off', 'device', 'included'].includes(provider) ? { at: 'overview' } : { at: 'connect', provider })}
          onStatus={keep}
        />
      ) : (
        <>
          <Title>{texts.title}</Title>
          <p>{s.operatorOnly}</p>
        </>
      )}
      {screen.at === 'overview' && edition === null && (
        <section className="setup-card" aria-labelledby="setup-own">
          <h2 id="setup-own">{c.offer.title}</h2>
          <p className="muted">{c.offer.text}</p>
          <Link to={CONNECT_PATH} className={buttonClass('secondary', 'voice-open')}>
            {c.offer.action}
          </Link>
        </section>
      )}
      {voice}
    </div>
  );
}

function ChooseProvider({ status, onChosen, onStatus }: { status: Status; onChosen: (provider: ProviderName) => void; onStatus: (status: Status) => void }) {
  const [chosen, setChosen] = useState<ProviderName>(status.provider === 'included' && !status.configured ? 'off' : status.provider);
  const save = useMutation({ mutationFn: () => choose({ provider: chosen, url: '', model: '' }), onSuccess: onStatus });
  // Nothing more to ask for these.
  const complete = chosen === 'off' || chosen === 'device' || chosen === 'included';
  const next = async () => {
    if (complete && status.provider !== chosen) await save.mutateAsync();
    onChosen(chosen);
  };
  const { device } = status;
  const client = useQueryClient();
  /** What the host includes is on top with its yes; once it is on, one of the list. */
  const offered = status.included != null && !(status.provider === 'included' && status.configured);
  const options = [
    ...(status.included && !offered ? [{ value: 'included' as ProviderName, label: s.provider('included'), hint: `${status.included.operator} ${texts.included.goes.model}` }] : []),
    ...(device?.available ? [s.device] : []),
    ...s.options,
  ];
  const gone = status.reason && texts.included.gone[status.reason];
  return (
    <>
      <div className="setup-head">
        <Title>{s.title}</Title>
        <Points items={s.points} />
      </div>
      {gone && (
        <p className="setup-device" role="status">
          {gone}
        </p>
      )}
      {offered && (
        <>
          <IncludedOffer
            first="model"
            onDone={() => {
              onStatus(client.getQueryData<Status>(['assistant'])!);
              onChosen('included');
            }}
          />
          <h2>{texts.included.own}</h2>
        </>
      )}
      {device && !device.available && <p className="setup-device">{s.deviceOff[device.reason ?? ''] ?? s.deviceOffElse}</p>}
      <ChoiceGroup variant="list" label={s.title} options={options} selected={[chosen]} onToggle={setChosen} />
      {save.isError && <Problem code={codeOf(save.error)} />}
      <div className="setup-actions">
        <Button variant={offered ? 'secondary' : 'primary'} busy={save.isPending} disabled={chosen === 'off' && status.provider === 'off'} onClick={() => void next().catch(() => undefined)}>
          {complete ? s.save : s.next}
        </Button>
      </div>
    </>
  );
}

function Connect({ status, provider, onBack, onFound }: { status: Status; provider: ProviderName; onBack: () => void; onFound: (draft: Draft, models: Model[]) => void }) {
  const kept = status.provider === provider && status.has_key;
  const free = provider === 'compatible';
  const inBrowser = useEdition() !== null;
  const [key, setKey] = useState('');
  const [url, setUrl] = useState(status.provider === provider ? status.url : '');
  const [missing, setMissing] = useState<string | null>(null);
  const ids = { key: useId(), url: useId() };
  const help = s.help[provider];
  const draft: Draft = { provider, url: free ? url.trim() : '', key: key.trim() || undefined };
  const load = useMutation({
    mutationFn: () => fetchModels(draft),
    onSuccess: ({ models, error }) => {
      if (!error) onFound(draft, models);
    },
  });
  const submit = (event: FormEvent) => {
    event.preventDefault();
    const gap = free ? (url.trim() ? null : s.urlRequired) : key.trim() || kept ? null : s.keyRequired;
    setMissing(gap);
    if (!gap) load.mutate();
  };
  const code = load.data?.error ?? (load.isError ? (codeOf(load.error) ?? '') : null);
  return (
    <form onSubmit={submit} noValidate>
      <Title>{free ? s.serverTitle : s.keyTitle(s.provider(provider))}</Title>
      {help && (
        <div className="setup-help">
          <p id={`${ids.key}-help`}>{s.helpTitle}</p>
          <ol aria-labelledby={`${ids.key}-help`}>
            {help.steps.map((step) => (
              <li key={step}>{step}</li>
            ))}
          </ol>
          <a href={help.url} target="_blank" rel="noreferrer">
            {help.link}
          </a>
        </div>
      )}
      {free && (
        <Field htmlFor={ids.url} label={s.urlLabel} hint={s.urlHint} error={missing ?? undefined}>
          <TextInput id={ids.url} type="url" autoComplete="off" value={url} aria-invalid={missing !== null} onChange={(e) => setUrl(e.target.value)} />
        </Field>
      )}
      <Field htmlFor={ids.key} label={free ? s.keyOptional : s.keyLabel} hint={kept ? s.keyKept : inBrowser ? s.inBrowser.keyHint : s.keyHint} error={free ? undefined : (missing ?? undefined)}>
        <TextInput id={ids.key} type="password" autoComplete="off" spellCheck={false} value={key} aria-invalid={!free && missing !== null} onChange={(e) => setKey(e.target.value)} />
      </Field>
      {inBrowser && <p className="muted">{s.inBrowser.keyRisk}</p>}
      {code !== null && <Problem code={code} />}
      <Actions back={onBack} busy={load.isPending}>
        {s.next}
      </Actions>
    </form>
  );
}

function Local({ onBack, onFound }: { onBack: () => void; onFound: (url: string, models: Model[]) => void }) {
  const edition = useEdition();
  const [url, setUrl] = useState('');
  const id = useId();
  const search = useMutation({
    mutationFn: async () => {
      if (!url.trim()) return detect();
      const { models, error } = await fetchModels({ provider: 'local', url: url.trim() });
      if (error) throw new AssistantError(200, error);
      return { found: true, url: url.trim(), models };
    },
    onSuccess: ({ url: address, models }) => {
      if (models.length > 0) onFound(address, models);
    },
  });
  if (edition?.onPhone) {
    return (
      <>
        <div className="setup-head">
          <Title>{s.inBrowser.phoneTitle}</Title>
          <p>{s.inBrowser.phoneText}</p>
        </div>
        <div className="setup-actions">
          <Button variant="primary" onClick={onBack}>
            {s.inBrowser.phoneAction}
          </Button>
        </div>
      </>
    );
  }
  const missing = search.data && search.data.models.length === 0;
  // A page cannot tell a program that is not there from one that does not let it ask.
  const silent = edition && (search.data?.found === false || codeOf(search.error) === 'unreachable');
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        search.mutate();
      }}
      noValidate
    >
      <Title>{s.localTitle}</Title>
      <p>{s.localIntro}</p>
      {edition && <p className="muted">{s.inBrowser.permission}</p>}
      <Fold inside className="setup-more" label={s.localOther}>
        <Field htmlFor={id} label={s.urlLabel} hint={s.localOtherHint}>
          <TextInput id={id} type="url" autoComplete="off" value={url} onChange={(e) => setUrl(e.target.value)} />
        </Field>
      </Fold>
      {silent && edition.localHelp}
      {missing && !silent && (
        <div className="setup-help" role="alert">
          <p>{search.data.found ? s.localEmpty : s.localMissing}</p>
          {!search.data.found && (
            <a href={s.localUrl} target="_blank" rel="noreferrer">
              {s.localLink}
            </a>
          )}
        </div>
      )}
      {search.isError && !silent && <Problem code={codeOf(search.error)} />}
      <Actions back={onBack} busy={search.isPending}>
        {s.search}
      </Actions>
    </form>
  );
}

interface ModelProps {
  draft: Draft;
  models: Model[];
  chosen: string;
  onBack: () => void;
  onSaved: (status: Status) => void;
}

function ChooseModel({ draft, models, chosen, onBack, onSaved }: ModelProps) {
  const [model, setModel] = useState(models.length === 0 || models.some((m) => m.id === chosen) ? chosen : models.length === 1 ? models[0]!.id : '');
  const [missing, setMissing] = useState(false);
  const id = useId();
  const save = useMutation({ mutationFn: () => choose({ ...draft, model: model.trim() }), onSuccess: onSaved });
  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        setMissing(!model.trim());
        if (model.trim()) save.mutate();
      }}
      noValidate
    >
      <Title>{s.modelTitle}</Title>
      <Field htmlFor={id} label={s.modelLabel} hint={draft.provider === 'local' ? undefined : s.modelHint} error={missing ? s.modelRequired : undefined}>
        {models.length > 0 ? (
          <select id={id} className="ui-input" value={model} aria-invalid={missing} onChange={(e) => setModel(e.target.value)}>
            <option value="" disabled>
              {s.modelPick}
            </option>
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                {m.name}
              </option>
            ))}
          </select>
        ) : (
          <TextInput id={id} autoComplete="off" value={model} aria-invalid={missing} onChange={(e) => setModel(e.target.value)} />
        )}
      </Field>
      {save.isError && <Problem code={codeOf(save.error)} />}
      <Actions back={onBack} busy={save.isPending}>
        {s.save}
      </Actions>
    </form>
  );
}

function Ready({ status, onChange, onStatus }: { status: Status; onChange: () => void; onStatus: (status: Status) => void }) {
  const edition = useEdition();
  const test = useMutation({ mutationFn: check });
  const off = useMutation({ mutationFn: () => choose({ provider: 'off', url: '', model: '' }), onSuccess: onStatus });
  const onDevice = status.provider === 'device';
  const included = status.provider === 'included';
  const where = onDevice ? s.onDevice : status.local && status.provider === 'local' ? s.onComputer : s.provider(status.provider);
  return (
    <>
      <Title>{s.readyTitle}</Title>
      <section className="setup-card">
        <div className="setup-model">
          <strong>{onDevice ? s.deviceModel : included ? s.includedModel(status.host ?? '') : status.model}</strong>
          <span className="meta">
            {where}
            {status.region && `, ${status.region}`}
            {status.has_key && `, ${edition ? s.inBrowser.keyStored : s.keyStored}`}
          </span>
        </div>
        {!status.editable && <p className="meta">{s.byOperator}</p>}
        {status.editable && (
          <>
            <div className="setup-row">
              {!onDevice && (
                <Button busy={test.isPending} busyText={s.checking} onClick={() => test.mutate()}>
                  {s.check}
                </Button>
              )}
              <Button variant={onDevice ? 'secondary' : 'quiet'} onClick={onChange}>
                {s.change}
              </Button>
            </div>
            {test.data?.ok && (
              <p role="status">
                <State tone="done">{test.data.tools ? s.works : s.worksWithoutTools}</State>
              </p>
            )}
            {test.data?.ok === false && (edition && status.provider === 'local' && test.data.error === 'unreachable' ? edition.localHelp : <Problem code={test.data.error} />)}
            {(test.isError || off.isError) && <Problem code={null} />}
            <Button variant="quiet" className="setup-off" busy={off.isPending} onClick={() => off.mutate()}>
              {status.has_key ? s.turnOffWithKey : s.turnOff}
            </Button>
          </>
        )}
      </section>
      <Consent status={status} onStatus={onStatus} />
    </>
  );
}

function Consent({ status, onStatus }: { status: Status; onStatus: (status: Status) => void }) {
  const ids = { data: useId(), more: useId() };
  const save = useMutation({ mutationFn: ({ data, more }: { data: boolean; more: boolean }) => agreeTo(data, more), onSuccess: onStatus });
  if (!status.local && !status.consent_editable) return null;
  const options = [
    { value: true, label: s.yes },
    { value: false, label: s.no },
  ];
  return (
    <section className="setup-card">
      <h2>{s.seesTitle}</h2>
      {status.local ? (
        <>
          <p>{status.provider === 'device' ? s.seesDevice : s.seesLocal}</p>
          {status.provider === 'device' && <p className="muted">{s.deviceLimits}</p>}
        </>
      ) : (
        <>
          <Field labelId={ids.data} label={s.caseData(texts.receiver(status))} hint={s.caseDataHint}>
            <ChoiceGroup
              labelledBy={ids.data}
              options={options}
              selected={[status.case_data]}
              disabled={save.isPending}
              onToggle={(data) => save.mutate({ data, more: data && status.sensitive })}
            />
          </Field>
          {status.case_data && (
            <Field labelId={ids.more} label={s.sensitive} hint={s.sensitiveHint}>
              <ChoiceGroup labelledBy={ids.more} options={options} selected={[status.sensitive]} disabled={save.isPending} onToggle={(more) => save.mutate({ data: true, more })} />
            </Field>
          )}
          {save.isError && <Problem code={null} />}
        </>
      )}
    </section>
  );
}
