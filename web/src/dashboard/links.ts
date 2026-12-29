/** Every address the dashboard links to inside a case, in one place. */
import { questionLink, questionOfKey } from '../questions';
import type { Assessment, Catalogue } from '../types';
import { whyLink as why } from '../why';
import type { Origin } from './types';

/** Start page for another year of the people in this case. */
export const otherYearLink = (id: number, year: number) => `/start?von=${id}&jahr=${year}`;

export const caseLink = (id: number) => `/uebersicht?fall=${id}`;
/** The first open step, or the result once everything is answered. */
export const editLink = (id: number) => `/fall/${id}/los`;
/** The way to the tax office, and after sending what comes next. */
export const filingLink = (id: number) => `/fall/${id}/abgeben`;

export const whyLink = (id: number, { node, entity }: Pick<Origin, 'node' | 'entity'>) => why(id, node, entity);

export function answerLink(assessment: Assessment, catalogue: Catalogue, key: string): string | null {
  const question = questionOfKey(catalogue.questions, key, assessment.entities, assessment.filing === 'joint');
  return question ? questionLink(assessment.id, question) : null;
}
