import { formatMoney } from '../money';
import type { ThingName } from '../ui';
import demo from './demo.json';
import statistics from './statistics.json';
import worth from './worth.json';

/** The example person; the engine is asked about her in pakete/app/tests/test_overview.py. */
const { figures, year } = demo;
const euro = (amount: string) => formatMoney(amount).replace(',00', '');
const sheet = (amount: string) => formatMoney(amount).replace(/\s?€/, '');
const comma = (value: string) => value.replace('.', ',');
/** What the tax falls by for the craftsmen alone. */
const craftsmen = euro((demo.balances['0010'] as string).replace('-', ''));

/** German texts of the landing page. Every claim has to stay true to the app and docs/ABDECKUNG.md. */
export const l = {
  nav: { how: 'So geht es', open: 'Open Source', coverage: 'Für wen', get: 'Installieren', faq: 'Fragen', label: 'Seitenabschnitte' },
  cta: 'Jetzt starten',
  overview: 'Zur Übersicht',
  title: 'Mach deine Steuererklärung kostenlos selbst',
  lead: 'Du beantwortest Fragen zu deinem Jahr und siehst dabei, was du ungefähr zurückbekommst. Deine Angaben bleiben auf deinem Gerät.',
  leadNote: 'Geht für die Jahre 2023 bis 2026. Das Programm rechnet nur, eine Steuerberatung ist es nicht.',
  demo: {
    area: 'opensteuer',
    title: `Was kam ${year} bei dir vor?`,
    topics: {
      commute: { label: 'Weg zur Arbeit', hint: `${figures.km} km mit dem Auto`, thing: 'car', tab: 'job' },
      training: { label: 'Fortbildung', hint: `Kurs für ${euro(figures.training)}`, thing: 'cap', tab: 'job' },
      craftsmen: { label: 'Handwerker', hint: `${euro(figures.craftsmen)} Arbeitslohn`, thing: 'roller', tab: 'home' },
      donations: { label: 'Spenden', hint: `${euro(figures.donations)} im Jahr`, thing: 'tin', tab: 'provision' },
    } as Record<string, { label: string; hint: string; thing: ThingName; tab: string }>,
    result: 'Erstattung im Beispiel',
    note: `Gerechnet für eine erfundene Angestellte, ledig, mit ${euro(figures.gross)} brutto im Jahr ${year}.`,
  },
  /** Official figures (statistics.json); they describe everybody who filed, never the reader. */
  worth: {
    title: 'Die meisten bekommen Geld zurück',
    average: [euro(statistics.refund_average), 'bekamen sie im Schnitt zurück.'],
    people: {
      label: `Von ${comma(statistics.assessed_millions)} Millionen Menschen bekamen ${comma(statistics.refunded_millions)} Millionen Geld zurück, ${comma(statistics.paid_millions)} Millionen mussten nachzahlen`,
      text: `Jede Figur steht für eine Million Angestellte, die für ${statistics.year} eine Steuererklärung gemacht haben. Die grauen mussten nachzahlen.`,
    },
    source: statistics.source,
  },
  distance: {
    title: 'Wie weit fährst du zur Arbeit?',
    label: 'Kilometer zur Arbeit, eine Strecke',
    unit: 'km',
    result: (km: number) => `weniger Steuer bei ${km} Kilometern zur Arbeit.`,
    none: `So nah bringt der Weg allein noch nichts. ${euro(worth.lump_sum)} zieht das Finanzamt jedem ab.`,
    note: `Gerechnet für ${worth.year} mit ${euro(worth.gross)} brutto und ${worth.days} Fahrten im eigenen Auto.`,
  },
  years: {
    title: 'Noch nie eine gemacht?',
    text: 'Wer nicht abgeben muss, kann alte Jahre nachholen und bekommt auch dafür noch Geld zurück.',
    until: 'geht bis',
    note: 'Musstest du für ein Jahr abgeben, gilt eine kürzere Frist. Dann hol es am besten gleich nach.',
    link: 'So holst du alte Jahre nach',
  },
  steps: {
    title: 'So läuft es ab',
    items: [
      { title: 'Du tippst an, was bei dir vorkam', text: 'Das Auto steht für den Arbeitsweg, der Zahn für den Zahnarzt. Den Rest lässt du weg.' },
      { title: 'Du fotografierst den Lohnzettel', text: 'opensteuer liest die Beträge ab, und du schaust, ob sie stimmen.' },
      { title: 'Du gibst bei Mein ELSTER ab', text: 'Das ist die Seite der Finanzämter. opensteuer zeigt dir für jede Zeile, was du dort eintragen musst.' },
    ],
    wall: [
      ['tooth', 'health'],
      ['car', 'job'],
      ['blocks', 'family'],
      ['roller', 'home'],
      ['keys', 'rental'],
      ['tin', 'provision'],
      ['chart', 'money'],
      ['cap', 'job'],
      ['globe', 'about'],
    ] as Array<[ThingName, string]>,
    slip: `Lohnsteuer­bescheinigung ${year}`,
    lines: [
      ['Brutto­arbeitslohn', sheet(figures.gross)],
      ['Lohnsteuer', sheet(figures.wage_tax)],
      ['Renten­versicherung', sheet(figures.pension)],
      ['Kranken­versicherung', sheet(figures.health)],
    ],
    refund: 'Zurück vom Finanzamt',
    example: 'Beispiel mit einer erfundenen Person',
  },
  open: {
    title: 'Warum das nichts kostet',
    text: 'opensteuer rechnet auf deinem Gerät, deshalb brauchen wir dafür kaum Server. Und wir finden, dass niemand Geld bezahlen sollte, nur um seine Steuererklärung zu machen.',
    facts: [
      ['Am Ende kommt keine Rechnung', 'Du siehst dein Ergebnis und alle Zeilen für ELSTER, ohne etwas zu bezahlen.'],
      ['Open Source', 'Der Quellcode ist öffentlich. Wer sich auskennt, kann nachrechnen und uns sagen, wo etwas nicht stimmt.'],
      ['Ausrechnen verpflichtet zu nichts', 'Kommt eine Nachzahlung heraus und du musst nicht abgeben, lässt du es einfach.'],
      ['Nächstes Jahr geht es schneller', 'Name, Arbeitsweg und was sonst gleich bleibt, übernimmst du aus dem Vorjahr.'],
    ],
    chain: {
      label: 'Wie eine Handwerkerrechnung die Steuer senkt',
      bill: ['Deine Handwerkerrechnung', euro(figures.craftsmen), 'Arbeitslohn und Anfahrt'],
      rule: ['Davon zählen', `${figures.rate} Prozent`, '§ 35a EStG'],
      result: ['Weniger Steuer', craftsmen, 'im Jahr'],
    },
  },
  forgotten: {
    title: 'Das vergessen viele',
    text: 'So viel würde die Angestellte aus dem Beispiel jeweils zusätzlich zurückbekommen.',
    items: [
      ['washing', 'washer', 'job', 'Arbeits­kleidung waschen'],
      ['home_office', 'laptop', 'job', 'Tage im Homeoffice'],
      ['service_charges', 'flats', 'home', 'Neben­kosten der Wohnung'],
      ['union', 'megaphone', 'job', 'Gewerkschaft'],
      ['account', 'bankcard', 'job', 'Konto fürs Gehalt'],
      ['chimney', 'chimney', 'home', 'Schornstein­feger'],
      ['phone', 'phone', 'job', 'Handy und Internet'],
      ['training', 'cap', 'job', 'Kurse und Bücher'],
    ] as Array<[string, ThingName, string, string]>,
    note: `Gerechnet für ${year} mit ${euro(figures.gross)} brutto und ${figures.km} km Arbeitsweg, ledig. Bei dir kommt etwas anderes heraus.`,
  },
  coverage: {
    title: 'Geht das auch bei mir?',
    topics: [
      ['briefcase', 'Angestellte'],
      ['shop', 'Selbstständige'],
      ['armchair', 'Rente'],
      ['blocks', 'Paare und Familien'],
      ['key', 'Vermietung'],
      ['chart', 'Aktien und Zinsen'],
      ['leaf', 'Landwirtschaft'],
      ['globe', 'Ausland'],
    ],
    details: 'Genaue Liste ansehen',
    lead: 'Wenn etwas bei dir noch nicht geht, sagt opensteuer das. Einen Betrag, der falsch sein könnte, bekommst du dann nicht zu sehen.',
    yes: 'Geht',
    no: 'Noch nicht',
    rows: [
      [
        'Arbeit',
        'Arbeitslohn, Arbeitsweg, Homeoffice, Arbeitsmittel, Fortbildung, Dienstreisen, Firmenwagen nach einzelnen Fahrten, doppelte Haushaltsführung, Umzugskosten, Abfindungen, Kurzarbeitergeld, Nebenjob im Verein, Berufskraftfahrer, Aktivrente (ab 2026), Mobilitätsprämie, Arbeitnehmer-Sparzulage',
        'Umzüge ins oder aus dem Ausland, Sparzulage für mehrere gleiche Verträge, Strom von zu Hause für den Firmenwagen, mehrere Firmenwagen gleichzeitig',
      ],
      ['Familie', 'Ehepaare, Ehepartner im EU-Ausland, Kinder und Kinderbetreuung, volljährige Kinder in Ausbildung, Alleinerziehende, gezahlter und erhaltener Unterhalt', 'Kinder in einem Jahr mit Umzug ins oder aus dem Ausland'],
      [
        'Rente und Vorsorge',
        'Gesetzliche und private Renten, Betriebsrenten, Renten aus dem Ausland, Pensionen, Riester-Beiträge, Versorgungswerke, freiwillige Rentenbeiträge',
        'Nachzahlungen für mehrere Jahre, Riester-Guthaben auf einmal ausgezahlt',
      ],
      [
        'Kapitalerträge',
        'Zinsen, Dividenden, Fonds und Aktienverkäufe, Verluste, Günstigerprüfung, ausländische Quellensteuer, ausgezahlte Lebensversicherungen, vor 2009 gekaufte Fonds, Erträge über eine Gemeinschaft, Verkauf von GmbH-Anteilen',
        'Verdeckte Gewinnausschüttungen, gekaufte Lebensversicherungen, Wegzug ins Ausland mit Firmenanteilen',
      ],
      ['Vermietung', 'Mieteinnahmen, Zinsen, Reparaturen, Abschreibung, Denkmal-Abschreibung, verbilligte Vermietung', 'Gewerbliche Vermietung, Immobilien im Ausland'],
      ['Selbstständigkeit', 'Einnahmen-Überschuss-Rechnung, Abschreibung, Firmenwagen, Investitionsabzug, Betriebsverkauf, Ermäßigung für Gewerbesteuer, Beteiligung an KG oder GbR, Ehrenamt', 'Bilanz, Umsatzsteuer-Erklärung, begünstigte nicht entnommene Gewinne'],
      ['Land- und Forstwirtschaft', 'Gewinn nach Durchschnittssätzen, Einnahmen-Überschuss-Rechnung, Holznutzung nach Schäden, Hofverkauf', 'Einnahmen-Überschuss-Rechnung bei abweichendem Wirtschaftsjahr'],
      [
        'Haushalt und Gesundheit',
        'Handwerker, Haushaltshilfen, energetische Sanierung, Versicherungen, selbst gezahlte Krankenkasse, Krankheit, Behinderung, Pflege und Pflegeheim, Bestattung, Spenden (auch ins EU-Ausland oder an Stiftungen)',
        'Sanierung bei neuem Eigentümer innerhalb von drei Jahren',
      ],
      ['Ausland und Kirche', 'Einkünfte aus dem Ausland, ausländische Steuer, Grenzgänger, Vermietung im Ausland, beschränkte Steuerpflicht, Umzug ins oder aus dem Ausland, Dienstreisen ins Ausland, Kirchensteuer (auch bei Austritt und Umzug zwischen Bundesländern)', 'Verluste aus dem Ausland (außer Vermietung in der EU), Wegzug mit Firmenanteilen, Kirchensteuer in einzelnen Bundesländern (wenn nur einer in der Kirche ist), Kirchensteuer bei Umzug ins oder aus dem Ausland'],
    ],
  },
  /** What the edition without a server says instead. */
  browser: {
    upload: 'Die Lohnsteuerbescheinigung geht als Foto oder PDF. opensteuer liest die Beträge aus, und du schaust, ob sie stimmen.',
    data: [
      ['Beim Öffnen der Seite', 'Dein Browser lädt das Programm herunter. Danach kannst du auch ohne Internet weitermachen.'],
      ['Fragen an Batzi', 'Die eingebaute Hilfe läuft auf deinem Gerät. Richtest du ein Sprachmodell ein, gehen deine Fragen direkt an den Anbieter, den du gewählt hast.'],
      ['Steuererklärung abgeben', 'Das machst du selbst, mit deinem ELSTER-Zugang oder mit der Post.'],
      ['Sicherung', 'Wir haben keine Kopie von deinen Angaben. Speichere sie ab und zu als Datei, falls dein Gerät kaputtgeht.'],
    ],
    nextYear: ['Kann ich nächstes Jahr weitermachen?', 'Ja. Name, Arbeitsweg und alles andere, was sich nicht ändert, übernimmst du aus dem Vorjahr. Heb dafür die gespeicherte Datei auf.'],
  },
  data: {
    title: 'Deine Angaben bleiben bei dir',
    text: 'opensteuer rechnet und speichert auf deinem Gerät. Wir bekommen deine Angaben nicht und können sie deshalb auch nicht ansehen.',
    more: 'Wofür es das Internet braucht',
    here: ['Auf deinem Gerät', 'Name, Lohn, Belege und Ergebnis'],
    us: ['Bei uns', 'Nichts davon'],
    net: 'Internet',
    on: 'Dein Browser hat das Programm geladen. Schalte das Internet hier mal aus.',
    off: 'Auch ohne Internet kannst du weiter ausfüllen und rechnen.',
    items: [
      ['Arbeitsweg ausrechnen', 'Wenn du die Kilometer ausrechnen lässt, bekommt ein Kartendienst die beiden Adressen. Du kannst die Zahl auch selbst eintragen.'],
      ['Fragen an Batzi', 'Die eingebaute Hilfe kommt ohne Internet aus. Richtest du ein Sprachmodell ein, gehen deine Fragen an den Anbieter, den du gewählt hast.'],
      ['Steuererklärung abgeben', 'Das machst du selbst, mit deinem ELSTER-Zugang oder mit der Post.'],
    ],
  },
  get: {
    title: 'opensteuer installieren',
    text: 'Es läuft auf Windows, Mac und Linux. Wenn dein Handy im selben WLAN ist, kannst du es auch dort öffnen.',
    steps: [
      ['Docker installieren', 'Damit wird opensteuer gestartet. Für zu Hause kostet Docker nichts.'],
      ['Im Ordner von opensteuer eingeben', 'docker compose up -d'],
      ['Im Browser öffnen', 'Die Adresse ist localhost:8000. Beim ersten Mal legst du ein Passwort fest.'],
    ],
  },
  faq: {
    title: 'Häufige Fragen',
    items: [
      ['Ersetzt das eine Steuerberatung?', 'Nein. Das Programm rechnet mit dem, was du einträgst, und kann auch Fehler haben. Was am Ende gilt, steht im Bescheid vom Finanzamt. Bei einem komplizierten Fall hol dir lieber Hilfe.'],
      ['Schickt opensteuer die Erklärung ans Finanzamt?', 'Nein, das machst du selbst bei Mein ELSTER. Die Werte kannst du Zeile für Zeile kopieren. Die meisten Angestellten dürfen auch auf Papier abgeben.'],
      ['Kann ich nächstes Jahr weitermachen?', 'Ja. Name, Arbeitsweg und alles andere, was sich nicht ändert, übernimmst du aus dem Vorjahr. Die neuen Steuerregeln lädst du mit „Aktualisieren“ nach.'],
      ['Was passiert, wenn mein Fall nicht geht?', 'Meistens merkst du das schon beim Antippen am Anfang. Sonst steht es in der Übersicht, mit dem Grund. Mit deinen Angaben kannst du dann zur Steuerberatung oder zum Lohnsteuerhilfeverein gehen.'],
      ['Warum kann der Bescheid abweichen?', 'Vielleicht hat das Finanzamt etwas nicht anerkannt, oder es kennt Zahlen, die du vergessen hast. Trag den Bescheid ein, dann zeigt dir opensteuer, an welcher Stelle er abweicht.'],
      ['Kann ich den Code ansehen?', 'Ja, opensteuer ist freie Software unter der AGPL. Du darfst den Code lesen, benutzen und verändern.'],
    ],
  },
  closing: { title: 'Am besten legst du dir den Lohnzettel dazu.' },
  footer: 'opensteuer ist noch nicht fertig und kann falsch rechnen. Prüfe die Beträge, bevor du sie abgibst. Eine Steuerberatung ersetzt das Programm nicht.',
  /** The public site once everybody can use the program in the browser. */
  site: {
    note: 'Ohne Konto. Geht für die Jahre 2023 bis 2026.',
    data: 'So schützen wir deine Daten',
    fact: ['Du siehst, woher ein Betrag kommt', 'Tipp ihn an. Dann stehen dort deine Angaben und der Paragraf, nach dem gerechnet wurde.'],
    early: ['Kann ich schon für 2026 anfangen?', 'Ja. Trag ein, was du hast, und du siehst, was ungefähr herauskommt. Was in welche Zeile gehört, zeigt opensteuer, sobald es die Formulare dafür gibt.'],
    groups: {
      name: 'Alle Themen',
      groups: [
        ['/steuererklaerung/angestellte/', 'job', 'job', 'Angestellte'],
        ['/steuererklaerung/pendler/', 'money', 'thing:car', 'Pendler'],
        ['/steuererklaerung/viel-unterwegs/', 'about', 'thing:truck', 'Viel unterwegs'],
        ['/steuererklaerung/studium-ausbildung/', 'provision', 'thing:cap', 'Studium und Ausbildung'],
        ['/steuererklaerung/erster-job/', 'home', 'thing:suit', 'Erster Job'],
        ['/steuererklaerung/familien/', 'family', 'family', 'Familien und Allein­erziehende'],
        ['/ratgeber/rente-steuererklaerung/', 'provision', 'provision', 'Rente'],
        ['/steuererklaerung/nebenjob-selbststaendig/', 'about', 'business', 'Selbst­ständige und Nebenjob'],
        ['/steuererklaerung/vermieter/', 'home', 'rental', 'Vermietung'],
        ['/steuererklaerung/krypto-aktien/', 'money', 'capital', 'Krypto und Aktien'],
        ['/steuererklaerung/pflegekraefte/', 'health', 'thing:washer', 'Pflegekräfte'],
        ['/steuererklaerung/lehrkraefte/', 'job', 'thing:books', 'Lehrkräfte'],
        ['/steuererklaerung/elterngeld-kurzarbeit/', 'family', 'thing:stroller', 'Elterngeld und Kurzarbeit'],
      ] as Array<[address: string, tab: string, picture: string, label: string]>,
    },
    helpers: {
      title: 'Mit KI oder ganz ohne',
      link: 'Mehr zu KI-Assistenten',
      ways: [
        ['laptop', 'home', 'Ohne KI', 'Alle Fragen, die Hilfe und das Ausrechnen laufen auf deinem Gerät.', 'Deine Angaben verlassen dein Gerät nicht.'],
        ['megaphone', 'about', 'Mit KI', 'Auf Wunsch antwortet ein Sprachmodell, und du kannst sprechen statt tippen. Den Anbieter suchst du aus.', 'Der Anbieter bekommt deine Fragen. Manche sitzen in den USA.'],
      ] as Array<[ThingName, string, string, string, string]>,
    },
    account: ['Brauche ich ein Konto?', 'Nein, die ganze Steuererklärung geht ohne. Dafür gleicht opensteuer auch nichts zwischen deinen Geräten ab. Willst du wechseln, nimmst du deine Angaben als Datei mit.'],
    guides: {
      title: 'Erst mal nachlesen?',
      all: 'Alle Themen im Ratgeber',
      items: [
        ['pendlerpauschale', 'car', 'job', 'Pendler­pauschale'],
        ['handwerker-haushaltsnahe-dienstleistungen', 'roller', 'home', 'Handwerker und Haushalts­hilfen'],
        ['kinderbetreuungskosten', 'blocks', 'family', 'Kinder­betreuung'],
        ['krankheitskosten', 'tooth', 'health', 'Krankheits­kosten'],
        ['rente-steuererklaerung', 'armchair', 'provision', 'Steuer­erklärung in der Rente'],
        ['abgabefristen', 'calendar', 'about', 'Abgabefristen'],
      ] as Array<[string, ThingName, string, string]>,
    },
  },
  /** The public site while nobody can sign up or download yet. */
  soon: {
    badge: 'Bald online',
    note: 'Wir testen noch mit ein paar Leuten. Anmelden kannst du dich deshalb noch nicht.',
    faq: ['Wann geht es los?', 'Einen Termin haben wir noch nicht. Wenn es so weit ist, steht es auf dieser Seite.'],
    closing: 'Schau in ein paar Wochen noch mal vorbei.',
    open: 'Noch nicht. Wir veröffentlichen ihn zum Start, als freie Software unter der AGPL.',
    source: ['Open Source', 'Zum Start veröffentlichen wir den Quellcode. Wer sich auskennt, kann dann nachrechnen und uns sagen, wo etwas nicht stimmt.'],
    imprint: 'Impressum',
    privacy: 'Datenschutz',
    legal: 'Rechtliches',
    back: 'Zur Startseite',
    missing: 'Diese Seite gibt es nicht.',
  },
};
