import { expect, test } from 'vitest';
import { abroad, readTrip } from './tell';

const read = (text: string) => readTrip(text, 2025)?.draft ?? null;

test.each([
  ['Vom 12. bis 14. März zur Messe in Kassel, 240 km mit dem eigenen Auto', { from: '2025-03-12', to: '2025-03-14', place: 'Kassel', purpose: 'Messe', km: '240' }],
  ['Am 5. Mai nach Hamburg, Bahn 89,50 Euro, Hotel 120 Euro', { from: '2025-05-05', to: '2025-05-05', place: 'Hamburg', tickets: '89,50', hotel: '120' }],
  ['12.3. bis 14.3. in Frankfurt am Main', { from: '2025-03-12', to: '2025-03-14', place: 'Frankfurt am Main' }],
  ['Am 03.11.2025 von 8 bis 18 Uhr in Bad Homburg', { from: '2025-11-03', to: '2025-11-03', place: 'Bad Homburg', hours: 'exact', fromTime: '08:00', toTime: '18:00' }],
  ['am zwölften Juni zur Schulung nach Leipzig', { from: '2025-06-12', to: '2025-06-12', place: 'Leipzig', purpose: 'Schulung' }],
  ['vom 30. Juni bis 2. Juli in Köln', { from: '2025-06-30', to: '2025-07-02', place: 'Köln' }],
  ['am 8. September für 3 Tage nach Wien', { from: '2025-09-08', to: '2025-09-10', place: 'Wien' }],
  ['Kundentermin in Ulm, den ganzen Tag, 96 Kilometer', { place: 'Ulm', purpose: 'Kundentermin', hours: 'long', km: '96' }],
  ['Seminar am 4. und 5. April in Bonn', { from: '2025-04-04', to: '2025-04-05', place: 'Bonn', purpose: 'Seminar' }],
  ['Montage in Kiel', { place: 'Kiel', purpose: 'Montage' }],
])('%s', (text, draft) => {
  expect(read(text)).toEqual(draft);
});

test('what is not clear stays empty', () => {
  // Two days apart are two trips, a day without a month is none, and one way is not the whole way.
  expect(read('Am 4. und 9. April in Bonn')).toEqual({ place: 'Bonn' });
  expect(read('Am 12. in Kassel')).toEqual({ place: 'Kassel' });
  expect(read('In Kassel, einfache Strecke 120 km')).toEqual({ place: 'Kassel' });
  expect(read('In Kassel, ungefähr 120 km')).toEqual({ place: 'Kassel' });
  expect(read('Am 31. Februar in Kassel')).toEqual({ place: 'Kassel' });
  expect(read('Mit dem Zug 300 km nach Ulm')).toEqual({ place: 'Ulm' });
  expect(read('Das war schön')).toBeNull();
});

test('a place abroad gets its entry of the official list', () => {
  const list = [
    { value: 'frankreich__paris', label: 'Frankreich, Paris' },
    { value: 'frankreich__im_uebrigen', label: 'Frankreich, andere Orte' },
    { value: 'oesterreich', label: 'Österreich' },
  ];
  expect(['Paris', 'Lyon', 'Wien', 'Österreich', 'Kassel'].map((place) => abroad(place, list))).toEqual(['frankreich__paris', 'frankreich__im_uebrigen', 'oesterreich', 'oesterreich', null]);
  // Only the country was named: the form asks for the place.
  expect(abroad('Frankreich', list)).toBe('');
});
