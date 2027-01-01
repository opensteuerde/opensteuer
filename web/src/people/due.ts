import { formatDate } from '../dashboard/model';
import type { Deadline } from '../types';
import { p } from './texts';

/**
 * Until when a year can be filed. Nobody has said yet whether they have to, so both days are always named: the
 * voluntary one alone would be a wrong promise for everybody who has to file.
 */
export function dueText(year: number, deadline: Deadline | null | undefined): string | null {
  if (!deadline) return null;
  const mandatory = formatDate(deadline.mandatory);
  const adviser = formatDate(deadline.adviser);
  const voluntary = formatDate(deadline.voluntary);
  if (deadline.running) return p.due.running(year);
  if (!deadline.mandatory_over) return p.due.open(mandatory, adviser, voluntary);
  return deadline.voluntary_over ? p.due.over(voluntary) : p.due.voluntary(mandatory, adviser, voluntary);
}
