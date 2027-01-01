import { useEffect, useRef, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router';
import { areasOf } from '../charts/model';
import { Failed } from '../components/Failed';
import { Refusals } from '../components/Refusals';
import { Locked } from '../filing/Locked';
import { FieldsView } from '../flow/FieldsView';
import { GroupView } from '../flow/GroupView';
import { Waiting } from '../flow/Waiting';
import { caseLink } from '../dashboard/links';
import { stepPath } from '../flow/names';
import { CheckView } from '../people/CheckView';
import { SummaryView } from '../flow/SummaryView';
import { Tip as TipBox } from '../flow/Tip';
import { StepSuggestion } from '../suggest/Suggestions';
import { need } from '../conditions';
import { feel } from '../haptics';
import { isRequired, LEFT_OVER, nextStep, planSteps, sectionsOf, SUMMARY, type Case, type Step } from '../plan';
import { SAVINGS_SEEN } from '../savings/SavingsPage';
import { takenTip } from '../savings/taken';
import { savingsLink } from '../savings/Teaser';
import { useHelpAbout } from '../shell/help';
import '../rewards/rewards.css';
import { AreaDone } from '../rewards/AreaDone';
import { t } from '../texts';
import { VoicePage } from '../voice/mode';
import type { Assessment, FactView, Question, Result, Tip } from '../types';
import { caseOf, caseStatus, useCase, type LoadedCase } from '../useCase';

export function Flow() {
  const id = Number(useParams().id);
  const { loaded, failed, missing } = useCase(id);
  if (failed) return <Failed missing={missing} />;
  if (!loaded) return <Waiting />;
  const { assessment } = loaded.case;
  const { submission } = assessment;
  if (submission && !submission.reopened) return <Locked id={id} sent={submission} />;
  return (
    <VoicePage year={assessment.year} id={id} names={assessment.entities.flatMap((e) => [e.label ?? '', e.address ?? ''])} begun={(assessment.interview.seen ?? []).length > 0}>
      <FlowSteps id={id} loaded={loaded} />
    </VoicePage>
  );
}

/** The step the address asks for: by id, by a question it contains, or the first open one. */
function stepFor(loaded: LoadedCase, wanted: string | null, question: string | null): Step | undefined {
  if (question) {
    return loaded.steps.find((s) => s.kind === 'fields' && s.questions.some((q) => q.key === question));
  }
  return wanted === 'summary' ? SUMMARY : loaded.steps.find((s) => s.id === wanted);
}

/** The tip that fits the field or tile in use, else the first one of the step. */
function tipFor(c: Case, step: Step, active: string | null, question: Question | undefined): Tip | undefined {
  const { tips } = c.catalogue;
  if (step.kind === 'group') return tips[active ?? ''] ?? tips[step.group];
  if (step.kind !== 'fields') return undefined;
  const of = (q: Question | undefined) => (q ? (tips[q.pattern ?? ''] ?? tips[q.topic ?? '']) : undefined);
  return of(question) ?? tips[step.screen] ?? step.questions.map(of).find(Boolean);
}

/** Whether the step on screen lies behind or before the last one; it comes in from that side. None on the first one. */
function useWay(steps: Step[], step: Step): 'on' | 'back' | undefined {
  const [seen, setSeen] = useState<{ id: string; way?: 'on' | 'back' }>({ id: step.id });
  if (seen.id === step.id) return seen.way;
  const at = (id: string) => steps.findIndex((s) => s.id === id);
  const way = at(step.id) < at(seen.id) ? 'back' : 'on';
  setSeen({ id: step.id, way });
  return way;
}

function FlowSteps({ id, loaded }: { id: number; loaded: LoadedCase }) {
  const [params] = useSearchParams();
  const navigate = useNavigate();
  const client = useQueryClient();
  /** Question the engine turned out to need when the step was left. */
  const demanded = (useLocation().state as { demanded?: string } | null)?.demanded;
  const wanted = params.get('s');
  const linkedKey = params.get('frage');
  const found = stepFor(loaded, wanted, linkedKey);
  // The step on screen stays until the user moves on, even while the list around it changes.
  const shown = useRef<Step | null>(null);
  const step = found ?? (shown.current && shown.current.id === wanted ? shown.current : nextStep(loaded.case, loaded.steps, null));
  shown.current = step;
  const root = useRef<HTMLDivElement>(null);
  const way = useWay(loaded.steps, step);
  const [active, setActive] = useState<string | null>(null);
  const [finishedArea, setFinishedArea] = useState<{ group: string; key: number } | null>(null);

  useEffect(() => {
    if (wanted !== step.id && !linkedKey) navigate(stepPath(id, step), { replace: true });
  }, [wanted, step.id, linkedKey, id, navigate, step]);

  // The new question gets the focus: the linked field, else the first field where typing does not
  // bring up an on-screen keyboard, else the heading.
  useEffect(() => {
    const area = root.current;
    if (!area) return;
    setActive(null);
    // A typed field carries its key itself; a choice is reached through its first button.
    const linked = linkedKey
      ? (area.querySelector<HTMLElement>(`[data-key="${linkedKey}"]`) ?? area.querySelector<HTMLElement>(`[data-field="${linkedKey}"] .ui-choice, [data-field="${linkedKey}"] select`))
      : null;
    const touch = typeof window.matchMedia !== 'function' || window.matchMedia('(pointer: coarse)').matches;
    const target = linked ?? (touch ? null : area.querySelector<HTMLElement>('[data-autofocus]')) ?? area.querySelector<HTMLElement>('h1');
    linked?.closest('details')?.setAttribute('open', '');
    target?.focus({ preventScroll: !linked });
    if (!linked) window.scrollTo?.(0, 0);
  }, [step.id, linkedKey]);

  const index = loaded.steps.findIndex((s) => s.id === step.id);
  const total = loaded.steps.length - 1;
  const question = step.kind === 'fields' ? (step.questions.find((q) => q.key === active) ?? step.questions[0]) : undefined;
  useHelpAbout({ questionKey: question?.key });

  async function done(to: Step | string, complete = false) {
    // Some questions are optional until an answer on the same step makes the engine need them, e.g. the
    // reference amount of an older pension. Then the step stays and points to the field.
    const now = () => caseOf(loaded.case.catalogue, client.getQueryData<Assessment>(['assessment', id]) ?? loaded.case.assessment, client.getQueryData<FactView[]>(['facts', id]) ?? [], client.getQueryData<Result>(['result', id]));
    const { values } = now();
    const optional = complete && step.kind === 'fields' ? step.questions.filter((q) => values[q.key] === undefined && q.default === null && !isRequired(q, values) && need(q, values) !== 'hidden') : [];
    // The next question is shown at once and the calculation follows. The end of the flow waits for it, because
    // only the current result knows whether something is still missing.
    const wanted = typeof to === 'string' ? to : to.id;
    const atEnd = ['open', 'summary', LEFT_OVER].includes(wanted);
    if (optional.length > 0 || atEnd) await client.refetchQueries({ queryKey: ['result', id] }, { cancelRefetch: false });
    const current = now();
    const demand = optional.find((q) => current.result?.missing.some((m) => m.key === q.key));
    if (demand) return void navigate(`${stepPath(id, step)}&frage=${encodeURIComponent(demand.key)}`, { replace: true, state: { demanded: demand.key } });
    if (wanted === 'back') return void navigate(-1);
    if (!atEnd) {
      const target = loaded.steps.find((s) => s.id === wanted);
      // An area is finished.
      if (target && 'group' in target && 'group' in step && target.group !== step.group) {
        feel('done');
        setFinishedArea({ group: step.group, key: Date.now() });
      }
      return void navigate(stepPath(id, wanted));
    }
    const steps = planSteps(current);
    const next = nextStep(current, steps, null);
    // Before the result: what could still save taxes, once, and again after a tip was answered.
    const status = caseStatus(current, steps);
    const finished = next === SUMMARY && status.open === 0 && status.refusals.length === 0 && current.result?.balance != null;
    if (finished) feel('done');
    if (finished && (!current.assessment.interview.seen?.includes(SAVINGS_SEEN) || takenTip(id))) return void navigate(savingsLink(id), { state: { round: true } });
    navigate(stepPath(id, next));
  }

  const previous = index > 0 ? loaded.steps[index - 1] : undefined;
  const tip = tipFor(loaded.case, step, active, question);
  // What keeps the case from being computed is said at the answer that caused it, and matters more than a tip.
  const refusals = step.kind === 'fields' ? loaded.status.refusals.filter((r) => step.questions.some((q) => q.key === r.key)) : [];
  const box = (used: string | null) => (
    <StepSuggestion c={loaded.case} steps={loaded.steps} step={step} active={used}>
      {tip && <TipBox tip={tip} />}
    </StepSuggestion>
  );
  const back = previous ? stepPath(id, previous) : caseLink(id);
  if (step.kind === 'summary') {
    return (
      <div className="flow flow--summary" ref={root}>
        <SummaryView id={id} loaded={loaded} back={back} />
      </div>
    );
  }
  if (step.kind === 'check') {
    return (
      <div className="flow flow--check" ref={root}>
        <CheckView case={loaded.case} steps={loaded.steps} id={id} back={back} onDone={(to) => void done(to)} />
      </div>
    );
  }
  return (
    <div className={`flow flow--${step.kind}`} data-way={way} ref={root}>
      <p className="step-count sr-only" aria-live="polite">
        {t.step.count(index + 1, total)}
      </p>
      {finishedArea && (
        <AreaDone key={finishedArea.key} id={id} group={finishedArea.group} areas={areasOf(sectionsOf(loaded.case, loaded.steps, null))} />
      )}
      {step.kind === 'fields' ? (
        <FieldsView
          key={`${step.id}/${demanded ?? ''}/${linkedKey ?? ''}`}
          case={loaded.case}
          step={step}
          id={id}
          back={back}
          demanded={demanded}
          linked={linkedKey}
          onActive={setActive}
          hint={tip?.text}
          onDone={(to, complete) => void done(to, complete)}
          tip={
            refusals.length > 0 ? (
              <aside className="card" aria-label={t.result.checkEntries}>
                <Refusals id={id} refusals={refusals} case={loaded.case} steps={loaded.steps} atQuestion />
              </aside>
            ) : (
              box(null)
            )
          }
        />
      ) : (
        <GroupView key={step.id} case={loaded.case} step={step} id={id} back={back} add={params.get('add')} onActive={setActive} onDone={(to) => void done(to)} hint={tip?.text} tip={box(active ?? params.get('add'))} />
      )}
    </div>
  );
}
