import { useEffect, useId, useState, type CSSProperties } from 'react';
import { ApiError } from '../../api';
import { expectation, fromInput, toInput } from '../../answers';
import { TextInput } from '../../ui';
import { Accept } from './Accept';
import { tryValue, type Tried } from './api';
import { Difference } from './Figures';
import { b, balanceText } from './texts';
import type { TryBlock } from './types';

/** A slider sends many values; only the one it rests on is computed. */
const REST_MS = 180;

/** One number of the case to play with: the difference to the result of today follows at once. */
export function TryOut({ block, caseId }: { block: TryBlock; caseId: number }) {
  const id = useId();
  const [draft, setDraft] = useState(() => toInput(block, block.start));
  const [stored, setStored] = useState(block.value);
  const [tried, setTried] = useState<(Tried & { value: string }) | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const parsed = fromInput(block, draft);
  const value = 'value' in parsed && parsed.value !== '' ? parsed.value : null;

  useEffect(() => {
    if (value === null) return;
    const stop = new AbortController();
    const wait = setTimeout(() => {
      tryValue(caseId, block.key, value, stop.signal).then(
        (found) => {
          // An answer that was overtaken by a newer value does not count any more.
          if (stop.signal.aborted) return;
          setFailed(null);
          setTried({ ...found, value });
        },
        (error: unknown) => {
          if (!stop.signal.aborted) setFailed(error instanceof ApiError && error.status === 422 ? expectation(block) : b.try.failed);
        },
      );
    }, REST_MS);
    return () => {
      clearTimeout(wait);
      stop.abort();
    };
  }, [block, caseId, value]);

  const error = failed ?? ('error' in parsed ? parsed.error : null);
  const end = Number(block.end);
  const at = Math.min(Math.max(Number(value ?? 0), 0), end);
  const waits = tried?.value !== value;
  return (
    <section className="answer-block" aria-labelledby={`${id}-name`}>
      <div className="block-try">
        <label id={`${id}-name`} htmlFor={id}>
          {block.question}
        </label>
        <span className="block-number">
          <TextInput
            id={id}
            className="ui-input--number"
            inputMode={block.whole ? 'numeric' : 'decimal'}
            autoComplete="off"
            value={draft}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? `${id}-err` : undefined}
            onChange={(event) => setDraft(event.target.value)}
          />
          <span>{block.unit}</span>
        </span>
        <input
          type="range"
          className="block-slider"
          min={0}
          max={end}
          step={Number(block.step)}
          value={at}
          aria-label={b.try.slider(block.question)}
          aria-valuetext={`${toInput(block, String(at))} ${block.unit}`}
          style={{ '--at': `${(at * 100) / end}%` } as CSSProperties}
          onChange={(event) => setDraft(toInput(block, event.target.value))}
        />
      </div>
      {error && (
        <p id={`${id}-err`} className="ui-field-error" role="alert">
          {error}
        </p>
      )}
      {tried && !error && (
        <div className="block-sheet" data-waits={waits || undefined}>
          {tried.then === null || tried.difference === null ? (
            <p>{b.try.incomplete}</p>
          ) : (
            <>
              <p>
                <Difference amount={tried.difference} />
              </p>
              <p>
                {b.try.result}: {balanceText(tried.then)}
              </p>
            </>
          )}
        </div>
      )}
      <div className="block-actions">
        <Accept caseId={caseId} facts={{ [block.key]: value }} disabled={value === null || error !== null || waits || value === (stored ?? '0')} onStored={() => setStored(value)} />
      </div>
    </section>
  );
}
