/** Pages for what people look for before they start: a year, a way to file, years they missed. One page for each question. */
import { law, type Guide, type Page } from './guide-types';

const CHECKED = '2027-01-01';
const WHICH: Array<[string, string]> = [
  ['im Jahr 2026 abgeben wollte', '2025'],
  ['im Jahr 2027 abgeben will', '2026'],
];
const which = (title: string) => ({
  title,
  text: ['Eine Steuererklärung heißt nach dem Jahr, in dem du das Geld verdient hast. Abgegeben wird sie ein Jahr später.'],
  table: { head: ['Wer sie', 'braucht das Steuerjahr'], rows: WHICH.map(([who, year]) => [who, `[${year}](/steuererklaerung/${year}/)`]) },
});

export const ways: Guide[] = [
  {
    slug: '2026',
    tab: 'job',
    thing: 'calendar',
    name: 'Steuererklärung 2026',
    title: 'Steuererklärung 2026: Frist, Neuerungen und ab wann es geht',
    description: 'Die Steuererklärung für 2026 gibst du 2027 ab. Alle Termine, was sich für 2026 geändert hat und wie du jetzt schon anfangen kannst.',
    heading: 'Was gilt für die Steuererklärung 2026?',
    answer: 'Du gibst sie 2027 ab, spätestens am {2026:deadline.mandatory}, wenn du dazu verpflichtet bist. Freiwillig hast du bis zum {2026:deadline.voluntary} Zeit.',
    example: {
      title: 'Derselbe Arbeitsweg in zwei Jahren',
      rows: [
        ['Einfacher Weg', '{example.commute.km} Kilometer'],
        ['Fahrten im Jahr', '{example.commute.days}'],
        ['Weniger Steuer für 2025', '{2025:example.commute.saving|€}'],
      ],
      result: ['Weniger Steuer für 2026', '{2026:example.commute.saving|€}'],
      text: 'Ledig, {person.gross} brutto im Jahr, sonst keine Werbungskosten. Der Unterschied kommt von der neuen Pendlerpauschale.',
    },
    blocks: [
      which('Meinst du 2026 oder 2025?'),
      {
        title: 'Was sich für 2026 geändert hat',
        table: {
          head: ['', '2025', '2026'],
          rows: [
            ['Grundfreibetrag', '{2025:tariff.basic_allowance}', '{2026:tariff.basic_allowance}'],
            ['[Arbeitsweg](/ratgeber/pendlerpauschale/), die ersten {2025:derived.commute_first_until} Kilometer', '{2025:employment.commuting_allowance_tiers.1|€}', '{2026:employment.commuting_allowance_tiers.1|€}'],
            ['Kindergeld im Monat', '{2025:children.child_benefit_per_month}', '{2026:children.child_benefit_per_month}'],
            ['Trainer und Ausbilder im Verein, steuerfrei', '{2025:business.volunteer_instructor_allowance}', '{2026:business.volunteer_instructor_allowance}'],
            ['Andere Ehrenämter, steuerfrei', '{2025:business.volunteer_honorary_allowance}', '{2026:business.volunteer_honorary_allowance}'],
          ],
        },
        text: ['Neu ist auch: Beiträge zur Gewerkschaft zählen für 2026 zusätzlich zu den {employment.employee_lump_sum}, die jeder Angestellte bekommt.'],
      },
      { title: 'Ab wann kannst du abgeben?', text: ['Mein ELSTER schaltet die Formulare am Anfang des Jahres frei. Warte trotzdem auf deine [Lohnsteuerbescheinigung](/ratgeber/lohnsteuerbescheinigung/). Arbeitgeber und Krankenkassen melden ihre Zahlen bis Ende Februar, vorher bearbeiten die Finanzämter kaum etwas.'] },
      { title: 'Jetzt schon anfangen', text: ['In opensteuer kannst du 2026 schon ausfüllen und siehst, was ungefähr herauskommt. In welche Zeile etwas gehört, zeigt es, sobald die Formulare dafür eingearbeitet sind.'] },
    ],
    questions: [
      ['Bekomme ich das Geld schneller, wenn ich früh abgebe?', 'Meistens ja, weil viele erst im Sommer abgeben. Wie lange es dauert, hängt von deinem Finanzamt ab.'],
      ['Kann ich 2025 und 2026 zusammen machen?', 'Du gibst für jedes Jahr eine eigene Erklärung ab. In opensteuer übernimmst du aus 2025, was gleich geblieben ist.'],
    ],
    sources: [law('ao_1977', '149'), law('estg', '9'), law('estg', '9a'), law('estg', '32a')],
    related: ['2025', 'abgabefristen', 'pendlerpauschale'],
    checked: CHECKED,
  },
  {
    slug: '2025',
    tab: 'about',
    thing: 'calendar',
    name: 'Steuererklärung 2025',
    title: 'Steuererklärung 2025: bis wann du sie noch abgeben kannst',
    description: 'Die Frist für 2025 ist vorbei, freiwillig geht es noch jahrelang. Was du jetzt tun kannst und welche Beträge für 2025 gelten.',
    heading: 'Kannst du die Steuererklärung 2025 noch abgeben?',
    answer: 'Ja, freiwillig geht es bis zum {2025:deadline.voluntary}. Wer abgeben musste, hatte bis zum {2025:deadline.mandatory} Zeit und sollte es jetzt nachholen.',
    blocks: [
      which('Meinst du 2025 oder 2026?'),
      { title: 'Du hättest abgeben müssen', text: ['Gib die Erklärung bald ab, auch ohne Aufforderung. Bei einer Nachzahlung kann ein Zuschlag dazukommen, und er wächst mit jedem Monat. Wie hoch er ist, steht unter [Abgabefristen](/ratgeber/abgabefristen/).', 'Macht ein Steuerbüro die Erklärung für dich, hast du bis zum {2025:deadline.adviser} Zeit.'] },
      {
        title: 'Diese Beträge gelten für 2025',
        table: {
          head: ['Posten', 'für 2025'],
          rows: [
            ['Grundfreibetrag', '{2025:tariff.basic_allowance}'],
            ['Pauschbetrag für Angestellte', '{2025:employment.employee_lump_sum}'],
            ['Arbeitsweg, bis Kilometer {2025:derived.commute_first_until}', '{2025:employment.commuting_allowance_tiers.1|€}'],
            ['Arbeitsweg, ab Kilometer {2025:derived.commute_second_from}', '{2025:employment.commuting_allowance_tiers.21|€}'],
            ['Homeoffice am Tag', '{2025:employment.home_office_daily_rate}'],
            ['Handwerker, höchster Abzug von der Steuer', '{2025:reductions.craftsmen_cap}'],
          ],
        },
      },
      { title: 'Was du mit opensteuer bekommst', text: ['Für 2025 sind die Formulare eingearbeitet. Du siehst dein Ergebnis und für jede Anlage, was in welche Zeile gehört.'] },
    ],
    questions: [
      ['Gibt es für eine späte freiwillige Erklärung einen Zuschlag?', 'Nein. Solange du nicht verpflichtet bist, darfst du dir bis zum letzten Tag Zeit lassen.'],
      ['Gelten die neuen Beträge auch rückwirkend?', 'Nein. Für 2025 zählen die Regeln von 2025, egal wann du abgibst. opensteuer rechnet jedes Jahr mit seinen eigenen.'],
    ],
    sources: [law('ao_1977', '149'), law('ao_1977', '152'), law('ao_1977', '169'), law('estg', '46')],
    related: ['2026', 'nachholen', 'elster-steuererklaerung'],
    checked: CHECKED,
  },
  {
    slug: 'nachholen',
    tab: 'provision',
    thing: 'coins',
    name: 'Steuererklärung nachholen',
    title: 'Steuererklärung nachholen: freiwillig vier Jahre rückwirkend',
    description: 'Wer nicht abgeben muss, kann die Steuererklärung vier Jahre rückwirkend machen. Diese Jahre gehen 2027 noch, und so holst du sie nach.',
    heading: 'Wie viele Jahre kannst du die Steuererklärung nachholen?',
    answer: 'Freiwillig geht es vier Jahre zurück. 2027 sind das noch 2023, 2024 und 2025, und 2023 läuft am {2023:deadline.voluntary} ab.',
    blocks: [
      {
        title: 'Diese Jahre gehen noch',
        text: ['Die Erklärung muss am letzten Tag beim Finanzamt sein. Der Poststempel reicht nicht.'],
        table: { head: ['Steuerjahr', 'freiwillig bis'], rows: ['2023', '2024', '2025', '2026'].map((year) => [year, `{${year}:deadline.voluntary}`]) },
      },
      {
        title: 'Freiwillig oder Pflicht?',
        text: ['Freiwillig ist es für die meisten Angestellten mit einem Arbeitgeber und ohne andere Einkünfte. Musstest du abgeben, gilt diese lange Frist nicht. Alle Fälle stehen unter [Abgabefristen](/ratgeber/abgabefristen/).'],
      },
      {
        title: 'Diese Jahre zuerst',
        list: ['Das älteste, weil seine Frist als Erstes abläuft', 'Jahre, in denen du nur ein paar Monate gearbeitet hast', 'Jahre mit weitem Arbeitsweg, viel Homeoffice oder einer bezahlten Fortbildung', 'Das Jahr, in dem du geheiratet hast'],
      },
      {
        title: 'So gehst du vor',
        steps: [
          ['Papiere suchen', 'Du brauchst die Lohnsteuerbescheinigung von jedem Jahr. Fehlt eine, frag deinen alten Arbeitgeber oder ruf die Zahlen in Mein ELSTER ab.'],
          ['Ausrechnen', 'Fang in opensteuer mit dem ältesten Jahr an. Danach übernimmst du Namen, Arbeitsweg und andere Angaben ins nächste.'],
          ['Ergebnis ansehen', 'Lohnt sich ein Jahr nicht, lässt du es weg. Du musst nicht alle abgeben.'],
          ['Einzeln abgeben', 'Jedes Jahr hat in Mein ELSTER ein eigenes Formular.'],
        ],
      },
      {
        title: 'Und wenn du zahlen müsstest?',
        text: ['Ausrechnen verpflichtet dich zu nichts. opensteuer schickt nichts ab. Siehst du eine Nachzahlung und musst nicht abgeben, bleibt es dabei.', 'Hast du schon abgegeben und der Bescheid ist schlechter als gedacht, kannst du die Erklärung einen Monat lang zurücknehmen. Das geht nur, wenn sie freiwillig war.'],
      },
    ],
    questions: [
      ['Geht 2022 noch?', 'Freiwillig nicht mehr. Diese Frist ist Ende 2026 abgelaufen. Musstest du für 2022 abgeben, hol es trotzdem nach.'],
      ['Gibt es Zinsen auf das Geld?', 'Ja, wenn das Steuerjahr lange genug zurückliegt. Sie beginnen fünfzehn Monate nach dem Ende des Steuerjahres, und das Finanzamt rechnet sie selbst aus.'],
    ],
    sources: [law('ao_1977', '169'), law('ao_1977', '170'), law('ao_1977', '233a'), law('estg', '46'), law('ao_1977', '355')],
    related: ['abgabefristen', '2025', 'erster-job'],
    checked: CHECKED,
  },
  {
    slug: 'online',
    tab: 'home',
    thing: 'laptop',
    name: 'Online selbst machen',
    title: 'Steuererklärung online selbst machen: diese Wege gibt es',
    description: 'Direkt bei Mein ELSTER, mit einem Steuerprogramm oder mit Hilfe: was die Wege unterscheidet und wie du deine Steuererklärung online selbst machst.',
    heading: 'Wie machst du deine Steuererklärung online selbst?',
    answer: 'Abgeben kannst du kostenlos bei Mein ELSTER, der Seite der Finanzämter. Was du dort einträgst, lässt du dir am besten vorher von einem Programm ausrechnen und erklären.',
    blocks: [
      {
        title: 'Drei Wege',
        table: {
          head: ['Weg', 'Gut, wenn', 'Worauf du achtest'],
          rows: [
            ['Nur Mein ELSTER', 'du die Formulare kennst', 'Es erklärt wenig und sagt dir nicht, was du vergessen hast.'],
            ['Programm und Mein ELSTER', 'du lieber Fragen beantwortest', 'Manche Programme schicken selbst ab, manche kosten Geld.'],
            ['Steuerberatung oder Lohnsteuerhilfe', 'dein Fall kompliziert ist', 'Es kostet Geld, dafür haftet jemand.'],
          ],
        },
      },
      { title: 'So geht es mit opensteuer', steps: [['Antippen, was vorkam', 'Arbeitsweg, Handwerker, Kinder. Was nicht passt, lässt du weg.'], ['Fragen beantworten', 'Der Betrag ändert sich mit jeder Antwort. Zu jeder Frage steht, wo du die Zahl findest.'], ['Werte übertragen', 'Du siehst für jede Anlage, was in welche Zeile gehört, und trägst es bei [Mein ELSTER](/ratgeber/elster-steuererklaerung/) ein.'], ['Abschicken', 'Das machst du selbst. opensteuer schickt nichts ans Finanzamt.']] },
      { title: 'Was du bereitlegen solltest', list: ['[Lohnsteuerbescheinigung](/ratgeber/lohnsteuerbescheinigung/) von jedem Arbeitgeber', 'Steuer-ID und Bankverbindung', 'Rechnungen von Handwerkern und die Nebenkostenabrechnung', 'Beiträge zu Versicherungen, die nicht über den Lohn laufen', 'Spendenquittungen und Kosten für die Kinderbetreuung'] },
      { title: 'Wann du dir Hilfe holen solltest', text: ['Bei einer Erbschaft, einem Betriebsverkauf oder Streit mit dem Finanzamt reicht ein Programm nicht. Dafür gibt es Steuerberatung und für Angestellte und Rentner die Lohnsteuerhilfevereine.'] },
    ],
    questions: [
      ['Brauche ich Vorwissen?', 'Nein. Du musst wissen, was in deinem Jahr passiert ist, und deine Papiere haben. Die Regeln kennt das Programm.'],
      ['Kann ich zwischendurch aufhören?', 'Ja. opensteuer speichert auf deinem Gerät, und du machst später an derselben Stelle weiter.'],
    ],
    sources: [law('estg', '25'), ['§\u00a04 StBerG', 'https://www.gesetze-im-internet.de/stberg/__4.html']],
    related: ['elster-steuererklaerung', 'ohne-elster', 'lohnsteuerbescheinigung'],
    checked: CHECKED,
  },
  {
    slug: 'ohne-elster',
    tab: 'family',
    thing: 'stamp',
    name: 'Ohne ELSTER',
    title: 'Steuererklärung ohne ELSTER: geht das auf Papier?',
    description: 'Wer die Steuererklärung noch auf Papier abgeben darf, woher du die Formulare bekommst und was hilft, wenn dir ELSTER zu kompliziert ist.',
    heading: 'Kannst du die Steuererklärung ohne ELSTER machen?',
    answer: 'Ja, als Angestellter oder in der Rente darfst du sie auf Papier abgeben. Mit Gewinn aus einem Betrieb oder freien Beruf musst du sie online schicken.',
    blocks: [
      {
        title: 'So geht es auf Papier',
        steps: [
          ['Formulare holen', 'Es gibt sie beim Finanzamt und zum Ausdrucken auf der Seite des Bundesfinanzministeriums. Achte auf das richtige Jahr.'],
          ['Werte ausrechnen', 'opensteuer zeigt dir für jede Anlage Zeile und Betrag. Die Nummern stehen genauso auf dem Papier.'],
          ['Ausfüllen und unterschreiben', 'Paare unterschreiben beide. Ohne Unterschrift gilt die Erklärung als nicht abgegeben.'],
          ['Abschicken', 'Mit der Post oder direkt in den Briefkasten vom Finanzamt. Mach vorher ein Foto von jeder Seite.'],
        ],
      },
      { title: 'Nur das Konto fehlt dir?', text: ['Ein [Konto bei Mein ELSTER](/ratgeber/elster-steuererklaerung/) kostet nichts. Mit dem Online-Ausweis geht es am selben Tag, sonst kommt ein Brief. Einen Teil der Zahlen kann ELSTER dann von selbst eintragen.'] },
      { title: 'Nur die Formulare verstehst du nicht?', text: ['Dafür musst du nichts über ELSTER wissen. opensteuer fragt dich in normalen Worten und rechnet aus, was in die Formulare kommt. Du überträgst am Ende nur noch die Beträge.'] },
      { title: 'Jemand anders soll abgeben', text: ['Eltern, Kinder und andere Angehörige dürfen dir kostenlos helfen und die Erklärung mit ihrem eigenen ELSTER-Konto schicken. Sonst dürfen das nur Steuerberatung und Lohnsteuerhilfevereine.'] },
    ],
    questions: [
      ['Dauert es auf Papier länger?', 'Oft ja, weil das Finanzamt die Seiten erst einlesen muss.'],
      ['Kann ich die Erklärung per E-Mail schicken?', 'Nein. Es geht nur über ELSTER oder unterschrieben auf Papier.'],
    ],
    sources: [law('estg', '25'), law('ao_1977', '150'), ['§\u00a06 StBerG', 'https://www.gesetze-im-internet.de/stberg/__6.html']],
    related: ['elster-steuererklaerung', 'online', 'rente-steuererklaerung'],
    checked: CHECKED,
  },
];

/** The page above all of these: how filing works from the first paper to the answer of the tax office. */
export const overview: Page = {
  path: '/steuererklaerung/',
  tab: 'about',
  thing: 'envelope',
  name: 'Steuererklärung',
  title: 'Steuererklärung machen: so geht es Schritt für Schritt',
  description: 'Wie du deine Steuererklärung machst, welche Papiere du brauchst und was für dich gilt: als Angestellte, im Studium, mit Kindern oder in der Rente.',
  heading: 'Wie machst du deine Steuererklärung?',
  answer: 'Du sammelst die Papiere vom letzten Jahr, lässt dir die Beträge ausrechnen und gibst sie bei Mein ELSTER oder auf Papier ab. Danach kommt der Bescheid mit der Post oder online.',
  blocks: [
    {
      title: 'Die fünf Schritte',
      steps: [
        ['Jahr wählen', 'Du machst sie immer für ein vergangenes Jahr. 2027 ist das meistens [2026](/steuererklaerung/2026/), und ältere kannst du [nachholen](/steuererklaerung/nachholen/).'],
        ['Papiere holen', 'Am wichtigsten ist die [Lohnsteuerbescheinigung](/ratgeber/lohnsteuerbescheinigung/). Dazu kommen Rechnungen und Bescheinigungen von Versicherungen.'],
        ['Ausrechnen', 'In opensteuer tippst du an, was bei dir vorkam, und beantwortest Fragen dazu. Du siehst dabei, was ungefähr herauskommt.'],
        ['Abgeben', 'Du überträgst die Werte zu [Mein ELSTER](/ratgeber/elster-steuererklaerung/) oder aufs [Papier](/steuererklaerung/ohne-elster/).'],
        ['Bescheid prüfen', 'Vergleich ihn mit deinem Ergebnis. Stimmt etwas nicht, hast du einen Monat Zeit für einen Einspruch.'],
      ],
    },
  ],
  questions: [
    ['Lohnt sich das?', 'Für die meisten ja. Laut [Statistischem Bundesamt](https://www.destatis.de/DE/Themen/Staat/Steuern/Lohnsteuer-Einkommensteuer/im-fokus-steuererklaerung.html) bekamen Angestellte für {statistics.year} im Schnitt {statistics.refund_average|€} zurück, wenn es eine Erstattung gab. Ein Teil musste nachzahlen.'],
    ['Was kostet das?', 'Mein ELSTER und opensteuer kosten nichts. Steuerberatung und Lohnsteuerhilfe kosten Geld.'],
    ['Muss ich eine machen?', 'Viele Angestellte müssen nicht. Ob du dazugehörst, steht unter [Abgabefristen](/ratgeber/abgabefristen/).'],
  ],
};
