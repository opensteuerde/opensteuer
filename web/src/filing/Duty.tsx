/** Why somebody has to file, or why that cannot be said yet. The answer itself comes from the server (`duty`). */
import { Link } from 'react-router';
import { useCatalogue } from '../hooks';
import { questionLink, questionOfKey } from '../questions';
import type { Assessment } from '../types';
import { f } from './texts';
import type { Duty } from './types';

export function DutyWhy({ assessment, duty }: { assessment: Assessment; duty: Duty }) {
  const catalogue = useCatalogue(assessment.year).data;
  if (duty.state === 'need_not') return <p>{f.duty.needNot}</p>;
  if (duty.state === 'must') {
    return duty.reasons.map((section) => (
      <p key={section}>
        {f.duty.reasons[section]} {section.replaceAll('§ ', '§\u00a0')}
      </p>
    ));
  }
  const next = duty.missing[0];
  const question = next === undefined || !catalogue ? null : questionOfKey(catalogue.questions, next, assessment.entities, assessment.filing === 'joint');
  if (question) {
    return (
      <p>
        {f.duty.missing} <Link to={questionLink(assessment.id, question)}>{question.text?.question ?? question.key}</Link>
      </p>
    );
  }
  return duty.doubt && <p>{f.duty.doubts[duty.doubt]}</p>;
}
