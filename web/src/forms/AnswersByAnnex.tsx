import { groupRows, formValue, isWorthShowing, type FormGroup, type FormRow } from '../form';
import { questionOfKey } from '../questions';
import { t } from '../texts';
import type { Assessment, Catalogue, FactView } from '../types';
import { CopyButton } from './CopyButton';

const MAIN_FORM = 'Mantelbogen';

/** Rows of one annex; what the form calls the line stands above the user's own wording. */
function byAnnex(groups: FormGroup[]): { annex: string; rows: (FormRow & { line: string })[] }[] {
  const annexes = new Map<string, (FormRow & { line: string })[]>();
  for (const group of groups) {
    const rows = annexes.get(group.annex) ?? [];
    rows.push(...group.rows.map((row) => ({ ...row, line: group.title })));
    annexes.set(group.annex, rows);
  }
  // The main form comes before its annexes, as in Mein ELSTER.
  return [...annexes].map(([annex, rows]) => ({ annex, rows })).sort((a, b) => Number(b.annex === MAIN_FORM) - Number(a.annex === MAIN_FORM));
}

/** The answers under the annex named in the catalogue, for a year without official forms. `published` have their lines already. */
export function AnswersByAnnex({ assessment, catalogue, facts, published }: { assessment: Assessment; catalogue: Catalogue; facts: FactView[]; published: string[] }) {
  const entities = assessment.entities;
  const rows: FormRow[] = [];
  for (const fact of facts) {
    if (!fact.current) continue;
    const question = questionOfKey(catalogue.questions, fact.key, entities, assessment.filing === 'joint');
    if (!question) continue;
    const stored = { key: fact.key, value: fact.current.value, origin: fact.current.origin };
    if (!isWorthShowing(question, stored)) continue;
    const { shown, copy } = formValue(question, stored.value);
    rows.push({ key: fact.key, label: question.text?.question ?? fact.key, value: shown, copy, question });
  }
  const annexes = byAnnex(groupRows(rows)).filter(({ annex }) => !published.includes(annex));
  return (
    <>
      {annexes.length === 0 && published.length === 0 && <p>{t.form.empty}</p>}
      <div className="form-columns">
        {annexes.length > 1 && (
          <nav className="form-index" aria-label={t.form.index}>
            <ul>
              {annexes.map((a, i) => (
                <li key={a.annex}>
                  <a href={`#annex-${i}`}>
                    <span>{a.annex}</span>
                    <span className="meta">{a.rows.length}</span>
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        )}
        <div className="form-annexes">
          {annexes.map((a, i) => (
            <section key={a.annex} id={`annex-${i}`} aria-labelledby={`annex-${i}-title`}>
              <h2 id={`annex-${i}-title`}>{a.annex}</h2>
              <ul className="form-rows">
                {a.rows.map((row) => (
                  <li key={row.key}>
                    <span className="form-label">
                      {row.line && <strong>{row.line}</strong>}
                      <span>{row.label}</span>
                    </span>
                    <span className="form-value">{row.value}</span>
                    <span className="form-copy">
                      <CopyButton label={row.label} text={row.copy} />
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
        </div>
      </div>
    </>
  );
}
