import { useRef, useState, type FormEvent, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { Button, ChoiceGroup, Icon, Thing, TOPIC_THINGS } from '../ui';
import { useStore } from '../hooks';
import { ActionBar, BackLink, SubmitButton } from './ActionBar';
import { Heading } from './Heading';
import { childCount, isChosen, nextStep, planSteps, type Case, type GroupStep, type Step } from '../plan';
import { droppedTopics, groupChanges, withTopics } from '../save';
import { t } from '../texts';
import type { Topic } from '../types';
import { askTopics } from '../voice/asks';
import { Hands } from '../voice/Hands';
import { useVoiceMode } from '../voice/mode';
import { Stage } from '../voice/Stage';
import { phrases } from '../voice/phrases';

interface Props {
  case: Case;
  step: GroupStep;
  id: number;
  back: string;
  /** The tile chosen last, for the tip beside the form. */
  onActive: (topic: string | null) => void;
  /** Topic to preselect, from a "did you think of it" hint. */
  add: string | null;
  onDone: (to: Step | string) => void;
  tip?: ReactNode;
  /** The same as a sentence, for the conversation. */
  hint?: string;
}

export function GroupView({ case: c, step, id, back, add, onActive, onDone, tip, hint }: Props) {
  const store = useStore();
  const [chosen, setChosen] = useState<string[]>(() => {
    const now = step.topics.filter((topic) => isChosen(c, topic, step.owner)).map((topic) => topic.id);
    return add && !now.includes(add) ? withImplied(step.topics, now, add) : now;
  });
  const [confirm, setConfirm] = useState(false);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const saving = useRef(false);
  const mode = useVoiceMode();
  const navigate = useNavigate();
  /** Something about the chosen tiles has to be read first. */
  const [byHand, setByHand] = useState(false);

  function toggle(topic: Topic) {
    setConfirm(false);
    onActive(topic.id);
    setChosen((now) => {
      if (!now.includes(topic.id)) return withImplied(step.topics, now, topic.id);
      // Without the job itself its expenses cannot apply either.
      return now.filter((id) => id !== topic.id && !step.topics.find((x) => x.id === id)?.implies.includes(topic.id));
    });
  }

  const family = step.group === 'family' && childCount(c.assessment) < 8;
  const unsupported = step.topics.filter((topic) => topic.unsupported && chosen.includes(topic.id));

  const aheadWith = (topics: string[]) => {
    const next: Case = { ...c, assessment: { ...c.assessment, interview: withTopics(c.assessment.interview, step, topics, c.catalogue.topics) } };
    return nextStep(next, planSteps(next), step.id);
  };

  async function save(topics = chosen, spoken = false) {
    if (saving.current) return;
    saving.current = true;
    setBusy(true);
    setFailed(false);
    try {
      const changes = groupChanges(c, step, topics);
      await store(id, spoken ? { ...changes, spoken: Object.keys(changes.facts ?? {}) } : changes);
      onDone(aheadWith(topics));
    } catch {
      setFailed(true);
      saving.current = false;
      setBusy(false);
      setConfirm(false);
    }
  }

  async function addChild() {
    await store(id, { interview: { ...c.assessment.interview, children: childCount(c.assessment) + 1 } });
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    if (busy) return;
    if (droppedTopics(c, step, chosen).length > 0 && !confirm) return setConfirm(true);
    void save();
  }

  const mayTalk = mode?.mayOffer(step.topics.map((topic) => topic.id));
  if (mode?.on && mayTalk && !byHand) {
    const take = (said: string[]) => {
      const topics = said.reduce((now, topic) => withImplied(step.topics, now, topic), [] as string[]);
      setChosen(topics);
      if (step.topics.some((topic) => topic.unsupported && topics.includes(topic.id)) || droppedTopics(c, step, topics).length > 0) return setByHand(true);
      void save(topics, true);
    };
    const options = step.topics.map(({ id: value, label, hint }) => ({ value, label, more: hint }));
    const onCommand = (command: string) => (command === 'type' ? mode.stop() : command === 'back' ? void navigate(back) : void save());
    return (
      <Stage ask={askTopics(step.id, step.title, options, chosen, { onAnswer: take, onCommand })} name={t.groupNames[step.group] as string} tip={hint} group={step.group} busy={busy} failure={failed ? t.saveFailed : null}>
        {family && (
          <Button variant="quiet" disabled={busy} onClick={() => void addChild()}>
            <Icon name="plus" />
            {t.group.addChild}
          </Button>
        )}
      </Stage>
    );
  }

  return (
    <form className="step" onSubmit={submit} noValidate>
      <Heading title={step.title} intro={t.group.intro} group={step.group} opening tip={tip} />
      <Hands text={phrases.byHand} />
      <ChoiceGroup<string>
        variant="tiles"
        label={step.title}
        options={step.topics.map((topic) => ({ value: topic.id, label: topic.label, hint: topic.hint, icon: <Thing name={TOPIC_THINGS[topic.id] ?? 'receipts'} /> }))}
        selected={chosen}
        onToggle={(topicId) => toggle(step.topics.find((x) => x.id === topicId) as Topic)}
      />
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
      {family && (
        <div className="side-actions">
          <Button variant="quiet" onClick={() => void addChild()}>
            <Icon name="plus" />
            {t.group.addChild}
          </Button>
        </div>
      )}
      <ActionBar>
        {failed && (
          <p role="alert" className="ui-field-error">
            {t.saveFailed}
          </p>
        )}
        {confirm ? (
          <div className="confirm" role="alertdialog" aria-label={t.group.dropTitle}>
            <p>
              <strong>{t.group.dropTitle}</strong> {droppedTopics(c, step, chosen).map((d) => d.topic.label).join(', ')}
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
            <BackLink to={back} />
            <SubmitButton busy={busy}>{chosen.length > 0 ? t.step.next : t.group.none}</SubmitButton>
          </div>
        )}
      </ActionBar>
    </form>
  );
}

function withImplied(topics: Topic[], now: string[], id: string): string[] {
  const implied = topics.find((topic) => topic.id === id)?.implies ?? [];
  return [...new Set([...now, id, ...implied])];
}
