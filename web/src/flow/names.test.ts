import { expect, it } from 'vitest';
import { aboutLine } from './names';

it.each([
  ['Muster GmbH', 'employment', 'Bei Muster GmbH'],
  ['Arbeitgeber 2', 'employment', 'Bei Arbeitgeber 2'],
  ['Muster GmbH, Eintrag 2', 'employment', 'Bei Muster GmbH, Eintrag 2'],
  ['Arbeitgeber', 'employment', null],
  ['Arbeitgeber, Eintrag 2', 'employment', 'Eintrag 2'],
  ['Betrieb', 'business', null],
  ['Rente', 'pension', null],
  ['Praxis', 'business', 'Praxis'],
  ['Mia', null, 'Mia'],
  [null, 'employment', null],
])('%s of kind %s reads %s', (about, kind, line) => {
  expect(aboutLine(about, kind)).toBe(line);
});
