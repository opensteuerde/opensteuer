// The whole year on one page: every tile of every area, the common ones first. It replaces the page of each area, so
// that after it only the questions are left that belong to what was chosen (docs/app/e8-rewards.md).

import { useMemo, useRef, useState, type FormEvent } from 'react';
import { Link, Navigate, useNavigate, useParams } from 'react-router';
import { ActionBar, SubmitButton } from '../flow/ActionBar';
import { Heading } from '../flow/Heading';
import { TellField, type Waiting as Untaken } from '../flow/TellField';
import { Waiting } from '../flow/Waiting';
import { stepPath } from '../flow/names';
import { feel } from '../haptics';
import { useStore } from '../hooks';
import { HOUSEHOLD, isChosen, nextStep, planSteps, type Case, type GroupStep } from '../plan';
import { labelOf } from '../questions';
import { droppedTopics, groupChanges, together } from '../save';
import { t } from '../texts';
import type { Changes, Topic } from '../types';
import { Button, buttonClass, ChoiceGroup, GROUP_THINGS, Icon, Thing, TOPIC_THINGS } from '../ui';
import { useCase, type LoadedCase } from '../useCase';
import type { Ask } from '../voice/Stage';
import { Stage } from '../voice/Stage';
import { Hands } from '../voice/Hands';
import { useVoiceMode, VoicePage } from '../voice/mode';
import { phrases } from '../voice/phrases';
import { readCommand } from '../voice/understand';
import { readYear } from './read';
import { y } from './texts';
import './year.css';

export const yearLink = (id: number) => `/fall/${id}/jahr`;

/** What most people have, in the order it is shown. */
const COMMON = ['employment', 'commute', 'home_office', 'work_costs', 'travel', 'childcare', 'craftsmen', 'services', 'illness', 'other_insurance', 'donations', 'benefits', 'pension_received', 'capital'];

/** The chosen tiles of each area, by the id of its step. */
type Chosen = Record<string, string[]>;
const isGroup = (step: { kind: string }): step is GroupStep => step.kind === 'group';

export function YearPage() {
  const id = Number(useParams().id);
  const { loaded, failed } = useCase(id);
  if (failed) return <p className="page ui-field-error">{t.loadFailed}</p>;
  if (!loaded) return <Waiting />;
  const { assessment } = loaded.case;
  // A return that was sent, or one without people, has nothing to choose here.
  if ((assessment.submission && !assessment.submission.reopened) || !loaded.steps.some(isGroup)) return <Navigate to={`/fall/${id}/los`} replace />;
  return (
    <VoicePage year={assessment.year} id={id} names={assessment.entities.flatMap((e) => [e.label ?? '', e.address ?? ''])} begun={false}>
      <Year id={id} loaded={loaded} />
    </VoicePage>
  );
}

function withImplied(topics: Topic[], now: string[], id: string): string[] {
  return [...new Set([...now, id, ...(topics.find((topic) => topic.id === id)?.implies ?? [])])];
}

/** Everything chosen on the page as one change; each area builds on the one before. */
export function yearChanges(c: Case, steps: GroupStep[], chosen: Chosen): { changes: Changes; next: Case } {
  let next = c;
  const parts: Changes[] = [];
  for (const step of steps) {
    const part = groupChanges(next, step, step.topics.map((topic) => topic.id).filter((topic) => chosen[step.id]?.includes(topic)));
    parts.push(part);
    next = { ...next, assessment: { ...next.assessment, interview: part.interview ?? next.assessment.interview } };
  }
  return { changes: together(...parts), next };
}

/** The areas as they are with these tiles: some tiles are only offered because of another one, such as those about abroad. */
function groupsOf(c: Case, chosen: Chosen): GroupStep[] {
  let groups = planSteps(c).filter(isGroup);
  for (let round = 0; round < 2; round++) groups = planSteps(yearChanges(c, groups, chosen).next).filter(isGroup);
  return groups;
}

const chosenNow = (c: Case, groups: GroupStep[]): Chosen => Object.fromEntries(groups.map((step) => [step.id, step.topics.filter((topic) => isChosen(c, topic, step.owner)).map((topic) => topic.id)]));

function Year({ id, loaded }: { id: number; loaded: LoadedCase }) {
  const { case: c } = loaded;
  const { year, entities } = c.assessment;
  const [chosen, setChosen] = useState<Chosen>(() => chosenNow(c, loaded.steps.filter(isGroup)));
  const groups = useMemo(() => groupsOf(c, chosen), [c, chosen]);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [confirm, setConfirm] = useState(false);
  /** How many people have told about their year. */
  const [told, setTold] = useState(0);
  const [byHand, setByHand] = useState(false);
  const waiting = useRef<Untaken>(new Set());
  const store = useStore();
  const navigate = useNavigate();
  const mode = useVoiceMode();

  const people = entities.filter((e) => e.kind === 'taxpayer');
  const joint = people.length > 1;
  // One person has everything in one list; with two, each has a list and what belongs to both comes last.
  const lists = joint ? [...people.map((p) => ({ owner: p.id, name: labelOf(p, entities), steps: groups.filter((g) => g.owner === p.id) })), { owner: HOUSEHOLD, name: null, steps: groups.filter((g) => g.owner === HOUSEHOLD) }] : [{ owner: people[0]?.id ?? HOUSEHOLD, name: null, steps: groups }];

  const toggle = (step: GroupStep, topic: Topic) => {
    setConfirm(false);
    setChosen((now) => {
      const mine = now[step.id] ?? [];
      const after = mine.includes(topic.id) ? mine.filter((x) => x !== topic.id && !step.topics.find((other) => other.id === x)?.implies.includes(topic.id)) : withImplied(step.topics, mine, topic.id);
      return { ...now, [step.id]: after };
    });
  };
  /** Ticks what the sentence of one person names; what belongs to the household counts from everybody. */
  const reach = (owner: string) => groups.filter((g) => g.owner === owner || g.owner === HOUSEHOLD);
  const tell = (owner: string, yes: string[], no: string[]) =>
    setChosen((now) => {
      const after = { ...now };
      for (const step of reach(owner)) {
        const named = step.topics.filter((topic) => yes.includes(topic.id)).reduce((list, topic) => withImplied(step.topics, list, topic.id), now[step.id] ?? []);
        after[step.id] = named.filter((x) => !no.includes(x));
      }
      return after;
    });

  const all = groups.flatMap((step) => step.topics.filter((topic) => chosen[step.id]?.includes(topic.id)));
  const unsupported = all.filter((topic) => topic.unsupported);
  const dropped = [...new Map(groups.flatMap((step) => droppedTopics(c, step, chosen[step.id] ?? [])).map((d) => [d.topic.id, d])).values()];

  async function save(event?: FormEvent) {
    event?.preventDefault();
    if (busy) return;
    // A sentence that was only typed is taken first, and its tiles are seen before anything is stored.
    if ([...waiting.current].map((take) => take()).some(Boolean)) return;
    if (dropped.length > 0 && !confirm) return setConfirm(true);
    setBusy(true);
    setFailed(false);
    try {
      const { changes, next } = yearChanges(c, groups, chosen);
      await store(id, changes);
      feel('done');
      navigate(stepPath(id, nextStep(next, planSteps(next), null)));
    } catch {
      setFailed(true);
      setBusy(false);
    }
  }

  const speaker = people[told];
  const topicsOf = (owner: string) => reach(owner).flatMap((step) => step.topics);
  if (mode?.on && !byHand && speaker && mode.mayOffer(topicsOf(speaker.id).map((topic) => topic.id))) {
    const topics = topicsOf(speaker.id);
    const name = joint ? labelOf(speaker, entities) : null;
    const labels = (ids: string[]) => topics.filter((topic) => ids.includes(topic.id)).map((topic) => topic.label.replaceAll('\u00ad', '')).join(', ');
    const ask: Ask<string[]> = {
      id: `year:${speaker.id}`,
      question: name ? y.voice.questionOf(name, year) : y.voice.question(year),
      hint: y.voice.hint,
      understand: (text) => {
        const command = readCommand(text);
        if (command) return { kind: 'command', command };
        const { yes } = readYear(topics, text);
        return yes.length > 0 ? { kind: 'answer', answer: yes } : { kind: 'unclear', say: y.voice.unclear };
      },
      aloud: labels,
      many: (ids) => ids.length > 1,
      show: (ids) => [{ label: t.nav.entries, text: labels(ids) }],
      onAnswer: (ids) => {
        tell(speaker.id, ids, []);
        setTold(told + 1);
      },
      onCommand: () => setByHand(true),
    };
    return (
      <div className="flow flow--group">
        <Stage ask={ask} name={y.title(year)} thing="application" busy={busy} failure={null} />
      </div>
    );
  }

  return (
    <div className="flow flow--group">
      <form className="step year" onSubmit={(event) => void save(event)} noValidate>
        <Heading title={y.title(year)} intro={y.intro} thing="application" opening />
        <Hands text={phrases.byHand} />
        {lists.map(({ owner, name, steps }) => {
          const tiles = steps.flatMap((step) => step.topics.map((topic) => ({ step, topic })));
          const common = COMMON.flatMap((topicId) => tiles.filter(({ topic }) => topic.id === topicId));
          const heading = joint ? (name ?? y.both) : null;
          return (
            <section key={owner} className="year-list" aria-label={heading ?? undefined}>
              {heading && <h2>{heading}</h2>}
              {owner !== HOUSEHOLD && <Sentence waiting={waiting.current} topics={topicsOf(owner)} onTold={(yes, no) => tell(owner, yes, no)} />}
              {common.length > 0 && <Tiles label={heading ?? y.title(year)} tiles={common} chosen={chosen} onToggle={toggle} />}
              <div className="year-more">
                {steps.map((step) => {
                  const rest = step.topics.filter((topic) => !COMMON.includes(topic.id));
                  if (rest.length === 0) return null;
                  const count = rest.filter((topic) => chosen[step.id]?.includes(topic.id)).length;
                  return (
                    <details key={step.id} className="card" data-tab={step.group}>
                      <summary>
                        <Thing name={GROUP_THINGS[step.group] ?? 'receipts'} />
                        <span>
                          <strong>{t.groupNames[step.group]}</strong>
                          <span>{count > 0 ? y.chosen(count) : rest.map((topic) => topic.label).join(', ')}</span>
                        </span>
                        <Icon name="chevron" size={20} />
                      </summary>
                      <Tiles label={t.groupNames[step.group] as string} tiles={rest.map((topic) => ({ step, topic }))} chosen={chosen} onToggle={toggle} />
                    </details>
                  );
                })}
              </div>
            </section>
          );
        })}
        {unsupported.length > 0 && (
          <div className="alert" role="alert">
            <strong>{t.group.unsupportedTitle}</strong>
            <ul>
              {unsupported.map((topic) => (
                <li key={topic.id}>{topic.reason}</li>
              ))}
            </ul>
            <p>{t.group.unsupportedText}</p>
          </div>
        )}
        <Link to={`/fall/${id}/los`} className={buttonClass('link', 'year-each')}>
          {y.each}
        </Link>
        <ActionBar>
          {failed && (
            <p role="alert" className="ui-field-error">
              {t.saveFailed}
            </p>
          )}
          {confirm ? (
            <div className="confirm" role="alertdialog" aria-label={t.group.dropTitle}>
              <p>
                <strong>{t.group.dropTitle}</strong> {dropped.map((d) => d.topic.label).join(', ')}
              </p>
              <div className="action-row">
                <Button variant="primary" busy={busy} busyText={t.step.saving} onClick={() => void save()}>
                  {t.group.drop}
                </Button>
                <Button variant="quiet" onClick={() => setConfirm(false)}>
                  {t.group.keep}
                </Button>
              </div>
            </div>
          ) : (
            <div className="action-row">
              <SubmitButton busy={busy}>{y.go(all.length)}</SubmitButton>
            </div>
          )}
        </ActionBar>
      </form>
    </div>
  );
}

function Tiles({ label, tiles, chosen, onToggle }: { label: string; tiles: { step: GroupStep; topic: Topic }[]; chosen: Chosen; onToggle: (step: GroupStep, topic: Topic) => void }) {
  return (
    <ChoiceGroup<string>
      variant="tiles"
      label={label}
      options={tiles.map(({ topic }) => ({ value: topic.id, label: topic.label, hint: topic.hint, icon: <Thing name={TOPIC_THINGS[topic.id] ?? 'receipts'} /> }))}
      selected={tiles.filter(({ step, topic }) => chosen[step.id]?.includes(topic.id)).map(({ topic }) => topic.id)}
      onToggle={(topicId) => {
        const hit = tiles.find(({ topic }) => topic.id === topicId);
        if (hit) onToggle(hit.step, hit.topic);
      }}
    />
  );
}

/** One sentence in place of many taps. */
function Sentence({ waiting, topics, onTold }: { waiting: Untaken; topics: Topic[]; onTold: (yes: string[], no: string[]) => void }) {
  return (
    <TellField
      waiting={waiting}
      label={y.tell}
      example={y.example}
      takeLabel={y.take}
      onTake={(text) => {
        const { yes, no } = readYear(topics, text);
        onTold(yes, no);
        return { taken: yes.length > 0, note: yes.length > 0 ? y.found(yes.length) : y.nothing };
      }}
    />
  );
}
