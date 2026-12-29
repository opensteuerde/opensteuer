import { describe, expect, it } from 'vitest';
import type { Question } from '../types';
import { readInteger, readNumbers, readOrdinal, wordsOf } from './numbers';
import { readBack, aloud } from './readback';
import { askTopics } from './asks';
import { say, v } from './texts';
import { afterNo, expectedUnit, questionNamed, readChoice, readCommand, readName, readPlace, readSeveral, readYesNo, understand } from './understand';

const ask = (key: string, type: Question['type'], text: string, over: Partial<Question> = {}): Question => ({
  key, pattern: key, type, section: 's', entity: 'source', required: true, default: null, whole: false, min: null, max: null, options: [], screen: 's', topic: null, problem: null,
  text: { label: text, question: text, help: '', where_to_find: '', form: '' }, ...over,
});
const labelled = (q: Question, label: string, hint?: string): Question => ({ ...q, text: { ...q.text!, label, hint } });

const km = labelled(ask('src.s1.commuting_km', 'number', 'Wie viele Kilometer sind es von zu Hause zur Arbeit?', { whole: true, min: '0', max: '1000' }), 'Weg zur Arbeit', 'Nur der Hinweg, auf dem kürzesten Weg mit dem Auto.');
const days = labelled(ask('src.s1.commuting_days', 'number', 'An wie vielen Tagen im Jahr bist du zur Arbeit gefahren?', { whole: true, min: '0', max: '366' }), 'Tage im Büro', 'Bei 5 Tagen die Woche meist 210 bis 220.');
const wage = labelled(ask('src.s1.gross_wage', 'amount', 'Wie viel hast du brutto verdient?'), 'Bruttolohn');
const tax = labelled(ask('src.s1.wage_tax', 'amount', 'Wie viel Lohnsteuer wurde abgezogen?'), 'Lohnsteuer');
const car = ask('src.s1.own_car', 'yes_no', 'Fährst du mit dem eigenen Auto?');
const born = ask('tp.p1.birth_date', 'date', 'Wann bist du geboren?', { entity: 'taxpayer' });
const bought = ask('src.s1.rental_acquired_date', 'date', 'Seit wann gehört dir das Haus?');
const area = ask('hh.area', 'number', 'Wie viele Hektar Wald hat dein Hof?', { min: '0' });
const TODAY = new Date(2026, 11, 23);
const read = (q: Question, text: string, others: Question[] = []) => understand(q, others, text, 2025, TODAY);
const value = (q: Question, text: string) => {
  const found = read(q, text);
  return found.kind === 'answer' ? found.answer[q.key] : found.kind === 'command' ? `<${found.command}>` : null;
};

describe('whole numbers in words', () => {
  it.each([
    ['null', 0], ['eins', 1], ['elf', 11], ['siebzehn', 17], ['einundzwanzig', 21], ['neunundneunzig', 99], ['hundert', 100], ['einhundert', 100], ['hunderteins', 101],
    ['hundertundeins', 101], ['zweihundertfünfzig', 250], ['neunhundertneunundneunzig', 999], ['tausend', 1000], ['eintausend', 1000], ['tausendundeins', 1001], ['zwölfhundert', 1200],
    ['neunzehnhundertneunzig', 1990], ['zweitausendfünfundzwanzig', 2025], ['einundfünfzigtausendzweihundertsechsundsechzig', 51266], ['dreihunderttausend', 300000],
    ['neunhundertneunundneunzigtausendneunhundertneunundneunzig', 999999],
  ])('%s', (word, expected) => expect(readInteger(wordsOf(word)[0] as string)).toBe(expected));

  it.each(['zwanzigeins', 'hunderthundert', 'zwanzighundert', 'tausendtausend', 'zehnhundert', 'fünfzigzwei', 'auto', ''])('%s is none', (word) => expect(readInteger(word)).toBeNull());

  it('knows every number below 10,000 again', () => {
    const units = ['', 'ein', 'zwei', 'drei', 'vier', 'fünf', 'sechs', 'sieben', 'acht', 'neun', 'zehn', 'elf', 'zwölf', 'dreizehn', 'vierzehn', 'fünfzehn', 'sechzehn', 'siebzehn', 'achtzehn', 'neunzehn'];
    const tens = ['', '', 'zwanzig', 'dreissig', 'vierzig', 'fünfzig', 'sechzig', 'siebzig', 'achtzig', 'neunzig'];
    const low = (n: number) => (n < 20 ? (n === 1 ? 'eins' : units[n]) : `${n % 10 ? `${units[n % 10]}und` : ''}${tens[Math.floor(n / 10)]}`);
    const said = (n: number): string => (n >= 1000 ? `${units[Math.floor(n / 1000)]}tausend${n % 1000 ? said(n % 1000) : ''}` : n >= 100 ? `${units[Math.floor(n / 100)]}hundert${low(n % 100)}` : (low(n) as string));
    for (let n = 1; n < 10000; n++) expect(readInteger(said(n)), said(n)).toBe(n);
  });

  it.each([['erster', 1], ['zweite', 2], ['dritten', 3], ['sechster', 6], ['siebter', 7], ['achten', 8], ['zwölfter', 12], ['fünfzehnter', 15], ['sechzehnten', 16], ['zwanzigster', 20], ['einunddreissigster', 31]])('%s', (word, expected) => expect(readOrdinal(word)).toBe(expected));
  it.each(['märz', 'heute', 'euro', 'zwanzigter', 'zweister'])('%s is no ordinal', (word) => expect(readOrdinal(word)).toBeNull());
});

describe('amounts', () => {
  it.each([
    ['einundfünfzigtausendzweihundertsechsundsechzig', '51266'], ['einundfünfzig tausend zwei hundert sechs und sechzig Euro', '51266'], ['51.266', '51266'], ['51266 €', '51266'], ['51 tausend 266 Euro', '51266'],
    ['51.266,40 €', '51266,40'], ['zwölfhundert', '1200'], ['eintausend zweihundert Euro fünfzig', '1200,50'], ['1200 Euro und 50 Cent', '1200,50'], ['zwölf Euro fünf', '12,05'], ['12,5 Euro', '12,5'],
    ['fünfzig Cent', '0,50'], ['achtzehn Komma fünf', '18,5'], ['achtzehn Komma null fünf', '18,05'], ['achtzehn Komma zwei fünf Euro', '18,25'], ['achtzehn Komma fünfundzwanzig', '18,25'],
    ['ungefähr 300 Euro', '300'], ['Das waren etwa dreihundert Euro.', '300'], ['also äh 300', '300'], ['300 oder so', '300'], ['nichts', '0'], ['gar nichts', '0'], ['null Euro', '0'], ['keine', '0'],
    ['zwei Millionen dreihunderttausend', '2300000'], ['1,5', '1,5'], ['nicht 300, sondern 400 Euro', '400'], ['im Jahr 2025 waren es 300 Euro', '300'], ['minus 200 Euro', '-200'], ['1.5 Euro', '1,5'],
    ['tausend', '1000'], ['ein Euro', '1'], ['300 Euro im Jahr', '300'],
  ])('%s', (text, expected) => expect(value(wage, text)).toBe(expected));

  it.each([
    '1,200', '51 266', '300 oder 400 Euro', 'zwischen 300 und 400', 'mehr als 300 Euro', 'über 300 Euro', 'unter 300 Euro', 'fast 300 Euro', '300 Euro im Monat', 'monatlich 300', '50 Euro pro Woche', 'zweimal 300 Euro',
    '3 mal 100 Euro', '300 Euro plus 50 Euro', '18 Kilometer', '190 Tage', 'viel Geld', 'die Hälfte', 'ein halbes Vermögen', 'fünfzigtausendzweihunderd', '300 nein 400', 'nicht 300', '12 Euro 500', 'achtzig Prozent',
    'jeweils 200 Euro', 'einen ganzen Batzen', '1234,567', '80 Prozent von 500 Euro',
  ])('asks again: %s', (text) => expect(read(wage, text).kind).toBe('unclear'));
});

describe('counts', () => {
  it.each([
    [km, '18 Kilometer', '18'], [km, 'achtzehn', '18'], [km, 'Das sind 18 km.', '18'], [km, 'so ungefähr achtzehn Kilometer', '18'], [km, 'zwei und zwanzig km', '22'], [km, 'einen Kilometer', '1'],
    [days, 'hundertneunzig Tage', '190'], [days, '190', '190'], [days, 'an 190 Tagen im Jahr', '190'], [days, 'keine Tage', '0'], [days, 'nie', '0'], [area, 'zweieinhalb Hektar', '2,5'], [area, 'anderthalb', '1,5'],
  ])('%#: %s', (q, text, expected) => expect(value(q, text)).toBe(expected));

  it.each([
    [km, '18 Komma 5 Kilometer'], [km, '20 Minuten'], [km, '500 Meter'], [km, '36 Kilometer hin und zurück'], [km, '1.200 Kilometer'], [km, 'ich habe ein Auto'], [km, '18 20'], [km, 'zehn bis zwölf'],
    [days, '5 Tage die Woche'], [days, 'fünf Tage in der Woche'], [days, '400 Tage'], [days, 'jeden Tag'], [days, 'zweimal die Woche'], [days, '4 Tage pro Woche und 46 Wochen'],
  ])('asks again: %#: %s', (q, text) => expect(read(q, text).kind).toBe('unclear'));

  it('knows the unit of a question', () => {
    expect([km, days, wage, area, born].map(expectedUnit)).toEqual(['km', 'days', 'euro', 'hectares', null]);
    expect(expectedUnit(ask('x.disability_degree', 'number', 'Wie hoch ist dein Grad der Behinderung?'))).toBeNull();
    expect(expectedUnit(ask('x.y', 'number', 'Wie viele volle Monate von 2025 waren vorbei?'))).toBe('months');
  });

  it('takes the name of a month where one is asked', () => {
    const month = ask('src.s1.company_car_1_from', 'number', 'Ab welchem Monat galt der Betrag?', { month: true, min: '1', max: '12', whole: true });
    expect(value(month, 'Im März')).toBe('3');
    expect(value(month, 'drei')).toBe('3');
    expect(value(month, 'März oder April')).toBeNull();
  });
});

describe('several values in one sentence', () => {
  it.each(['Ich fahre 24 Kilometer, etwa 190 Tage', '24 km und 190 Tage', 'an 190 Tagen, 24 Kilometer', 'vierundzwanzig Kilometer an hundertneunzig Tagen im Jahr'])('%s', (text) =>
    expect(read(km, text, [days])).toEqual({ kind: 'answer', answer: { [km.key]: '24', [days.key]: '190' } }));

  it('puts a value where its unit belongs, even if something else was asked', () => {
    expect(read(km, '190 Tage', [days])).toEqual({ kind: 'answer', answer: { [days.key]: '190' } });
  });

  it('uses the name of an amount', () => {
    expect(read(wage, 'Bruttolohn 50.000 Euro und Lohnsteuer 6.500 Euro', [tax])).toEqual({ kind: 'answer', answer: { [wage.key]: '50000', [tax.key]: '6500' } });
    expect(read(wage, 'Die Lohnsteuer war 6.500 Euro', [tax])).toEqual({ kind: 'answer', answer: { [tax.key]: '6500' } });
  });

  it.each([
    [km, '24 und 190', [days]], [km, '24 Kilometer, seit 3 Jahren', [days]], [wage, '50.000 Euro und 6.500 Euro', [tax]], [km, '24 Kilometer und 30 Kilometer', [days]],
    [wage, 'Bruttolohn und Lohnsteuer 6.500 Euro', [tax]], [km, 'gefahren bin ich 190', [days]], [days, '100 Tage und 90 Tage', [km]],
  ] as [Question, string, Question[]][])('asks again: %#: %s', (q, text, others) => expect(read(q, text, others).kind).toBe('unclear'));
});

describe('dates', () => {
  it.each([
    ['fünfzehnter März neunzehnhundertneunzig', '15.03.1990'], ['am fünfzehnten März neunzehnhundert neunzig', '15.03.1990'], ['15.3.90', '15.03.1990'], ['15.03.1990', '15.03.1990'], ['15. März 1990', '15.03.1990'],
    ['Ich bin am 15. März 1990 geboren.', '15.03.1990'], ['fünfzehnter dritter neunzig', '15.03.1990'], ['15 3 1990', '15.03.1990'], ['einunddreißigster Zwölfter neunzehnhundertneunundsiebzig', '31.12.1979'],
    ['erster Januar zweitausendfünf', '01.01.2005'], ['1. 1. 2005', '01.01.2005'], ['15031990', '15.03.1990'], ['1990-03-15', '15.03.1990'], ['sechster sechster sechsundachtzig', '06.06.1986'],
  ])('%s', (text, expected) => expect(value(born, text)).toBe(expected));

  it.each(['15. März', 'März 1990', '1990', '31.2.1990', '30. Februar 1990', '15.13.1990', '15.3.20', '15. März 2024', '15. März 1850', 'gestern', '15. oder 16. März 1990', '3.15.1990', 'im Frühling', '15.3.1990 oder 91'])('asks again: %s', (text) =>
    expect(read(born, text).kind).toBe('unclear'));

  it('reads later two-digit years where they are possible', () => expect(value(bought, '1.4.19')).toBe('01.04.2019'));
});

describe('yes and no', () => {
  it.each(['ja', 'Ja.', 'jo', 'jep', 'ja klar', 'na klar', 'genau', 'stimmt', 'das stimmt', 'Das ist richtig', 'ja, das stimmt', 'auf jeden Fall', 'ja, mit dem eigenen Auto', 'natürlich', 'passt', 'hab ich'])('yes: %s', (text) => expect(readYesNo(text)).toBe(true));
  it.each(['nein', 'Nö.', 'nee', 'nein danke', 'leider nicht', 'hab ich nicht', 'stimmt nicht', 'das ist nicht richtig', 'auf keinen Fall', 'gar nicht', 'noch nie', 'nein, ich habe kein Auto', 'keine', 'falsch', 'trifft nicht zu'])('no: %s', (text) => expect(readYesNo(text)).toBe(false));
  it.each(['', 'vielleicht', 'ich glaube ja', 'manchmal', 'teilweise', 'ja nein', 'nein, doch', 'ja, aber nicht immer', 'jein', 'eher nicht', 'mit dem Bus', 'kommt drauf an', 'ja oder nein', 'stimmt nicht ganz', 'doch'])('neither: %s', (text) => expect(readYesNo(text)).toBeNull());
  it('is an answer to the question asked', () => {
    expect(value(car, 'ja klar')).toBe(true);
    expect(value(car, 'nö')).toBe(false);
    expect(read(car, 'meistens').kind).toBe('unclear');
  });
});

describe('wishes', () => {
  it.each([
    ['unknown', 'weiß ich nicht'], ['unknown', 'Das weiß ich leider nicht.'], ['unknown', 'keine Ahnung'], ['unknown', 'Ich weiß es nicht'], ['skip', 'überspringen'], ['skip', 'Weiter'], ['skip', 'nächste Frage'], ['back', 'zurück'],
    ['back', 'eine Frage zurück'], ['back', 'falsch'], ['back', 'Nein, das hast du falsch verstanden'], ['repeat', 'wiederhole'], ['repeat', 'noch mal'], ['repeat', 'Wie bitte?'], ['repeat', 'Frage wiederholen'], ['explain', 'erklär mir das'],
    ['type', 'lieber tippen'], ['pause', 'Pause'], ['pause', 'Stopp'],
  ])('%s: %s', (command, text) => expect(readCommand(text)).toBe(command));
  it.each(['hin und zurück', '18 Kilometer', 'ja', 'nein', 'nichts', 'weiter weg als gedacht'])('none: %s', (text) => expect(readCommand(text)).toBeNull());
});

describe('choices', () => {
  const states = ['Baden-Württemberg', 'Bayern', 'Nordrhein-Westfalen', 'Niedersachsen', 'Sachsen', 'Sachsen-Anhalt', 'Rheinland-Pfalz'].map((label) => ({ value: label, label }));
  const classes = [['1', 'Klasse 1'], ['3', 'Klasse 3'], ['4', 'Klasse 4'], ['4f', 'Klasse 4 mit Faktor']].map(([v, label]) => ({ value: v as string, label: label as string }));
  const riester = [['none', 'Nein'], ['direct', 'Ja, durch meine Arbeit'], ['indirect', 'Ja, nur über meinen Ehepartner']].map(([v, label]) => ({ value: v as string, label: label as string }));
  const church = [['ev', 'Evangelisch'], ['rk', 'Römisch-katholisch'], ['other', 'Andere Gemeinschaft mit Kirchensteuer']].map(([v, label]) => ({ value: v as string, label: label as string }));

  it.each([
    [states, 'Ich wohne in Bayern', 'Bayern'], [states, 'Sachsen', 'Sachsen'], [states, 'Sachsen Anhalt', 'Sachsen-Anhalt'], [states, 'NRW', 'Nordrhein-Westfalen'], [states, 'Niedersachsen', 'Niedersachsen'], [states, 'Pfalz', 'Rheinland-Pfalz'],
    [classes, 'Steuerklasse eins', '1'], [classes, 'vier', '4'], [classes, 'Klasse vier mit Faktor', '4f'], [classes, 'Steuerklasse III', '3'], [riester, 'nein', 'none'], [riester, 'über meinen Ehepartner', 'indirect'],
    [riester, 'ja, durch die Arbeit', 'direct'], [church, 'katholisch', 'rk'], [church, 'Ich bin evangelisch', 'ev'], [church, 'protestantisch', 'ev'], [church, 'das zweite', 'rk'], [church, 'Nummer drei', 'other'],
  ])('%#: %s', (options, text, expected) => expect(readChoice(options, text)).toBe(expected));

  it.each([[riester, 'ja'], [states, 'Bremen'], [states, 'Bayern oder Sachsen'], [church, 'nicht evangelisch'], [church, 'gar nichts'], [classes, 'fünf'], [church, 'vielleicht evangelisch']])('asks again: %#: %s', (options, text) => {
    const found = readChoice(options, text);
    expect(found === null || found === 'several').toBe(true);
  });

  it('takes several points of a list', () => {
    const tiles = [{ value: 'commute', label: 'Weg zur Arbeit' }, { value: 'home', label: 'Homeoffice' }, { value: 'tools', label: 'Arbeitsmittel', more: 'Laptop, Schreibtisch, Werkzeug' }, { value: 'moving', label: 'Umzug' }];
    expect(readSeveral(tiles, 'Homeoffice und Umzug')).toEqual(['home', 'moving']);
    expect(readSeveral(tiles, 'der Weg zur Arbeit, Homeoffice und ein Laptop')).toEqual(['commute', 'home', 'tools']);
    expect(readSeveral(tiles, 'nichts davon')).toEqual([]);
    expect(readSeveral(tiles, 'nein')).toEqual([]);
    expect(readSeveral(tiles, 'Homeoffice und Kreuzfahrt')).toBeNull();
    expect(readSeveral(tiles, 'kein Homeoffice')).toBeNull();
  });
});

describe('reading back', () => {
  it.each([[wage, '1200,50', '1.200,50 Euro'], [wage, '51266', '51.266 Euro'], [km, '18', '18 Kilometer'], [days, '1', '1 Tag'], [car, true, 'Ja'], [born, '15.03.1990', '15. März 1990'], [area, '2,5', '2,5 Hektar']])('%#', (q, draft, shown) =>
    expect(readBack(q, draft)).toBe(shown));
  it('says cents', () => expect(aloud('1.200,05 Euro')).toBe('1.200 Euro und 5 Cent'));
  it('separates a correction from the no', () => {
    expect(afterNo('Nein, 20 Kilometer')).toBe('20 Kilometer');
    expect(afterNo('nö')).toBeNull();
    expect(afterNo('zwanzig')).toBeNull();
  });
  it('takes a name out of its sentence', () => {
    expect(readName('Ich arbeite bei der Muster GmbH.')).toBe('Muster GmbH');
    expect(readName('Muster und Söhne')).toBe('Muster und Söhne');
  });
});

it('never leaves out a part of a number silently', () => {
  for (const text of ['zweimal 50 Euro', '50 Euro fünfzigtausenderlei', '12 Komma', 'fünf Dutzend']) expect(readNumbers(wordsOf(text)).odd || readNumbers(wordsOf(text)).found.length !== 1, text).toBe(true);
});

describe('going back by name', () => {
  it.each([
    ['zurück zu den Kilometern', km], ['das Datum stimmt nicht', born], ['nein, die Tage stimmen nicht', days], ['nochmal zum Bruttolohn', wage], ['die Lohnsteuer ist falsch', tax],
  ])('%s', (text, question) => {
    expect(questionNamed(readPlace(text) ?? [], [km, days, wage, tax, born])).toBe(question);
  });

  it('takes no answer for a place, and guesses nothing', () => {
    expect(['achtzehn Kilometer', 'nein', 'ja, das stimmt', 'mit dem Auto', 'zu Hause'].map(readPlace)).toEqual([null, null, null, null, null]);
    expect(questionNamed(['datum'], [born, bought])).toBeNull();
    expect(questionNamed(['betrag'], [wage, tax])).toBeNull();
  });
});

it('knows other words for an option', () => {
  const options = [{ value: 'single', label: 'Ich allein', more: v.filing.single }, { value: 'joint', label: 'Wir als Ehepaar gemeinsam', more: v.filing.joint }, { value: 'separate', label: 'Verheiratet, aber jeder für sich', more: v.filing.separate }];
  expect(['allein', 'nur für mich', 'ich bin Single', 'zusammen', 'für uns beide', 'getrennt', 'verheiratet'].map((said) => readChoice(options, said))).toEqual(['single', 'single', 'single', 'joint', 'joint', 'separate', 'separate']);
});

it('takes back chosen topics only for a clear word', () => {
  const answer = (text: string) => {
    const reading = askTopics('g', 'Was trifft zu?', [{ value: 'a', label: 'Homeoffice' }, { value: 'b', label: 'Umzug' }], ['a'], { onAnswer: () => undefined, onCommand: () => undefined }).understand(text);
    return reading.kind === 'answer' ? reading.answer : null;
  };
  expect([answer('Umzug'), answer('nein'), answer('nichts davon')]).toEqual([['a', 'b'], ['a'], []]);
});

it('says that it was too much when one of two numbers fits', () => {
  expect(read(km, 'achtzehn Kilometer, hundertneunzig Tage')).toEqual({ kind: 'unclear', say: say.oneNumber });
});
