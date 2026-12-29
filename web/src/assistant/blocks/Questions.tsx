import { useQuery } from '@tanstack/react-query';
import { useEffect, useId, useRef, useState, type FormEvent } from 'react';
import { Link } from 'react-router';
import { ApiError } from '../../api';
import { expectation } from '../../answers';
import { parseDraft } from '../../flow/drafts';
import { isTapped, NONE, QuestionField, type Draft } from '../../flow/QuestionField';
import { useAssessment, useCatalogue, useResult, useStore } from '../../hooks';
import { t } from '../../texts';
import type { Question } from '../../types';
import { Button, buttonClass, Icon } from '../../ui';
import { fetchResult } from './api';
import { Result } from './Figures';
import { turnsOf } from './queue';
import { Settled } from './Settled';
import { b } from './texts';
import type { QuestionsBlock } from './types';

interface Props {
  block: QuestionsBlock;
  caseId: number;
  onLeave: () => void;
}

/** What the result still needs, one question at a time with its real field. At the end the result stands here. */
export function Questions({ block, caseId, onLeave }: Props) {
  const assessment = useAssessment(caseId).data;
  const catalogue = useCatalogue(assessment?.year).data;
  const result = useResult(caseId);
  const [answered, setAnswered] = useState<string[]>([]);
  const [skipped, setSkipped] = useState<string[]>([]);
  const card = useRef<HTMLElement>(null);
  const id = useId();

  // An answer can bring up the next question, and one that was given elsewhere is not asked again.
  const missing = result.data?.missing.map((q) => q.key) ?? block.keys;
  const turns = assessment && catalogue ? turnsOf(catalogue, assessment, missing).filter((turn) => !turn.keys.every((key) => answered.includes(key))) : null;
  const waiting = turns?.filter((turn) => !skipped.includes(turn.key)) ?? [];
  const turn = waiting[0];
  const passed = answered.length + (turns ? turns.length - waiting.length : 0);
  const of = passed + waiting.length;

  // The field that was answered is gone; the focus goes on with the questions.
  const before = useRef(turn?.key);
  useEffect(() => {
    if (before.current === turn?.key) return;
    const first = before.current === undefined;
    before.current = turn?.key;
    if (!first) card.current?.focus({ preventScroll: true });
  }, [turn?.key]);

  if (!turns) return null;
  if (!turn) {
    if (turns.length > 0) {
      return (
        <section className="answer-block" ref={card} tabIndex={-1} aria-label={b.questions.title}>
          <div className="block-below">
            <p>{b.questions.skipped(turns.length)}</p>
          </div>
          <div className="block-actions">
            <Button onClick={() => setSkipped([])}>{b.questions.again}</Button>
          </div>
        </section>
      );
    }
    return <Finished caseId={caseId} at={result.dataUpdatedAt} ready={!result.isFetching} onLeave={onLeave} />;
  }
  const skip = () => setSkipped([...skipped, turn.key]);
  return (
    <section className="answer-block" ref={card} tabIndex={-1} aria-labelledby={id}>
      <div className="block-progress">
        <h3 id={id} className="sr-only">
          {b.questions.title}
        </h3>
        <span className="block-bar" aria-hidden="true">
          <span style={{ transform: `scaleX(${(passed + 1) / of})` }} />
        </span>
        <span>{b.questions.at(passed + 1, of)}</span>
      </div>
      {turn.question ? (
        <Ask key={turn.key} question={turn.question} about={turn.title} caseId={caseId} onAnswered={() => setAnswered((keys) => [...keys, turn.key])} onSkip={skip} />
      ) : (
        <>
          <div className="block-below">
            <p className="block-lead">{turn.title}</p>
            <p>{b.questions.elsewhere}</p>
          </div>
          <div className="block-actions">
            <Link to={`/fall/${caseId}/los?frage=${encodeURIComponent(turn.key)}`} className={buttonClass('primary')} onClick={onLeave}>
              {b.questions.open}
            </Link>
            <Button variant="quiet" onClick={skip}>
              {b.questions.later}
            </Button>
          </div>
        </>
      )}
    </section>
  );
}

interface AskProps {
  question: Question;
  about: string;
  caseId: number;
  onAnswered: () => void;
  onSkip: () => void;
}

function Ask({ question, about, caseId, onAnswered, onSkip }: AskProps) {
  const store = useStore();
  const [draft, setDraft] = useState<Draft>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const tapped = isTapped(question);

  async function save(given: Draft) {
    const parsed = parseDraft(question, given);
    if ('error' in parsed) return setError(parsed.error);
    if (parsed.value === null) return setError(t.errors.required);
    setBusy(true);
    try {
      await store(caseId, { facts: { [question.key]: parsed.value } });
      onAnswered();
    } catch (failure) {
      const status = failure instanceof ApiError ? failure.status : 0;
      setError(status === 409 ? t.errors.conflict : status === 422 ? expectation(question) : t.saveFailed);
      setBusy(false);
    }
  }

  function change(value: Draft) {
    setDraft(value);
    setError(undefined);
    // One tap is the whole answer, as in the questionnaire.
    if (value !== undefined && (tapped || value === NONE)) void save(value);
  }

  return (
    <form
      className="block-ask"
      noValidate
      onSubmit={(event: FormEvent) => {
        event.preventDefault();
        if (!busy) void save(draft);
      }}
    >
      {about && <p className="meta">{about}</p>}
      <QuestionField question={question} single={false} value={draft} error={error} disabled={busy} onChange={change} />
      <div className="block-actions">
        {!tapped && (
          <Button type="submit" variant="primary" busy={busy}>
            {b.questions.next}
          </Button>
        )}
        <Button variant="quiet" disabled={busy} onClick={onSkip}>
          {b.questions.later}
        </Button>
      </div>
    </form>
  );
}

function Finished({ caseId, at, ready, onLeave }: { caseId: number; at: number; ready: boolean; onLeave: () => void }) {
  const { data, isError } = useQuery({ queryKey: ['assistant-result', caseId, at], queryFn: () => fetchResult(caseId), enabled: ready, gcTime: 0, retry: false });
  if (data?.block) {
    return (
      <Settled caseId={caseId} onLeave={onLeave}>
        <Result block={data.block} caseId={caseId} onLeave={onLeave} />
      </Settled>
    );
  }
  if (data || isError) {
    return (
      <section className="answer-block" aria-label={b.questions.title}>
        <div className="block-below">
          <p>{b.questions.noResult}</p>
        </div>
        <Link to={`/uebersicht?fall=${caseId}`} className="block-link" onClick={onLeave}>
          {b.result.open}
          <Icon name="next" />
        </Link>
      </section>
    );
  }
  return <p className="meta">{b.questions.busy}</p>;
}
