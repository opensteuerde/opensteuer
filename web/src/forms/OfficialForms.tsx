import { useFormTicks } from '../hooks';
import { t } from '../texts';
import type { Assessment, OfficialForm, OfficialFormsView, OfficialLine } from '../types';
import { Mark, Status } from '../ui';
import { CopyButton } from './CopyButton';

const place = (line: OfficialLine) => [line.line ? t.form.line(line.line) : t.form.noLine, line.kz && t.form.code(line.kz)].filter(Boolean).join(' · ');

export const textOf = (line: OfficialLine) => line.copy ?? line.value;

export const titleOf = (form: OfficialForm) => (form.instance ? `${form.name}, ${form.instance}` : form.name);

function problemText({ kind, text }: NonNullable<OfficialLine['problem']>): string {
  if (kind === 'missing') return t.form.missing(text);
  return kind === 'refused' ? t.form.refused(text) : text;
}

export function LineRow({ line, entered, onTick }: { line: OfficialLine; entered: string | undefined; onTick: (value: string | null) => void }) {
  const text = textOf(line);
  const done = text !== null && entered === text;
  // The Kennzahl keeps the name unique: the same label may stand in two columns.
  const name = `${place(line)}, ${line.label}${line.person ? `, ${line.person}` : ''}`;
  return (
    <li>
      <span className="line-place">{place(line)}</span>
      <span className="line-text">
        <strong>{line.label}</strong>
        {line.person && <span>{line.person}</span>}
        {line.edata && <span>{t.form.edata}</span>}
        {line.note && <span>{line.note}</span>}
        {line.problem?.kind === 'unknown' && <span>{line.problem.text}</span>}
        {line.problem && line.problem.kind !== 'unknown' && <Status tone="missing">{problemText(line.problem)}</Status>}
        {text !== null && entered !== undefined && !done && <Status tone="missing">{t.form.changed}</Status>}
      </span>
      {text !== null && (
        <>
          <span className="line-value">{line.value}</span>
          <span className="line-actions">
            {line.copy !== null && <CopyButton label={name} text={line.copy} />}
            <button type="button" className="ui-button ui-button--quiet line-tick" aria-pressed={done} aria-label={t.form.enteredLabel(name)} onClick={() => onTick(done ? null : text)}>
              <Mark />
              {t.form.entered}
            </button>
          </span>
        </>
      )}
    </li>
  );
}

/** The official forms of the year with line numbers, in the order of the forms. */
export function OfficialForms({ assessment, data }: { assessment: Assessment; data: OfficialFormsView }) {
  const { tick, failed } = useFormTicks(assessment.id);
  const entered = assessment.interview.form_done ?? {};
  if (data.forms.length === 0) return <p>{t.form.empty}</p>;
  const progress = (form: OfficialForm) => {
    const lines = form.lines.filter((line) => textOf(line) !== null);
    return t.form.done(lines.filter((line) => entered[line.id] === textOf(line)).length, lines.length);
  };
  return (
    <>
      <div className="form-columns form-columns--official">
        <nav className="form-needed" aria-labelledby="form-needed-title">
          <h2 id="form-needed-title">{t.form.needed}</h2>
          <ul>
            {data.forms.map((form, i) => (
              <li key={form.id}>
                <a href={`#form-${i}`}>{titleOf(form)}</a>
                <span className="meta">{progress(form)}</span>
              </li>
            ))}
          </ul>
        </nav>
        <div className="form-annexes">
          <p className="meta">{t.form.codeHelp}</p>
          {data.forms.map((form, i) => (
            <section key={form.id} id={`form-${i}`} aria-labelledby={`form-${i}-title`}>
              <h2 id={`form-${i}-title`}>{titleOf(form)}</h2>
              <ul className="line-rows">
                {form.lines.map((line) => (
                  <LineRow key={line.id} line={line} entered={entered[line.id]} onTick={(value) => tick(line.id, value)} />
                ))}
              </ul>
            </section>
          ))}
          <details className="form-sources">
            <summary>{t.form.sources}</summary>
            <ul>
              {data.sources.map((source) => (
                <li key={source.url}>
                  <a href={source.url} target="_blank" rel="noreferrer">
                    {source.title}
                  </a>
                  , {t.form.read(source.read.split('-').reverse().join('.'))}
                </li>
              ))}
            </ul>
          </details>
        </div>
      </div>
      {failed && (
        <p className="alert form-failed" role="alert">
          {t.form.tickFailed}
        </p>
      )}
    </>
  );
}
