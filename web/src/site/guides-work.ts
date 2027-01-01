/** Pages about work. Every sentence was compared with the sources named on its page. */
import { law, type Guide } from './guide-types';

const CHECKED = '2027-01-01';
const REDUCES = 'Werbungskosten senken dein zu versteuerndes Einkommen. Wie viel Steuer du dadurch sparst, hängt von deinem Steuersatz ab.';

export const work: Guide[] = [
  {
    slug: 'pendlerpauschale',
    tab: 'job',
    thing: 'car',
    name: 'Pendlerpauschale',
    title: 'Pendlerpauschale 2026 berechnen: {2026:employment.commuting_allowance_tiers.1|€} je Kilometer',
    description: 'So rechnest du die Pendlerpauschale für 2025 und 2026 aus: welche Tage zählen, welche Strecke gilt und ab wann sie sich lohnt. Mit Rechner.',
    heading: 'Wie hoch ist die Pendlerpauschale?',
    answer: 'Für 2026 zählen {2026:employment.commuting_allowance_tiers.1|€} für jeden vollen Kilometer, und zwar ab dem ersten. Gerechnet wird der einfache Weg an jedem Tag, an dem du zur Arbeit gefahren bist.',
    example: {
      title: 'Lea fährt mit dem Auto ins Büro',
      rows: [
        ['Einfacher Weg', '{example.commute.km} Kilometer'],
        ['Tage im Büro', '{example.commute.days}'],
        ['Satz für 2026', '{2026:employment.commuting_allowance_tiers.1|€}'],
      ],
      result: ['Pendlerpauschale', '{example.commute.amount|€}'],
      text: 'Lea ist ledig und verdient {person.gross} brutto. Sie zahlt dadurch {example.commute.saving|€} weniger Steuern als ohne den Arbeitsweg. Für 2025 wären es {2025:example.commute.amount|€} Pauschale und {2025:example.commute.saving|€} weniger Steuern.',
    },
    calculator: 'commute',
    blocks: [
      {
        title: 'Die Sätze für 2025 und 2026',
        table: {
          head: ['Jahr', 'Kilometer', 'Satz je Kilometer'],
          rows: [
            ['2026', 'ab dem ersten', '{2026:employment.commuting_allowance_tiers.1|€}'],
            ['2025', 'die ersten {2025:derived.commute_first_until}', '{2025:employment.commuting_allowance_tiers.1|€}'],
            ['2025', 'ab Kilometer {2025:derived.commute_second_from}', '{2025:employment.commuting_allowance_tiers.21|€}'],
          ],
        },
      },
      {
        title: 'Welche Tage zählen?',
        text: [
          'Jeder Tag, an dem du wirklich hingefahren bist, zählt einmal. Auch wenn du mittags zu Hause warst, bleibt es bei einer Fahrt.',
          'Urlaub, Krankheit und reine [Homeoffice-Tage](/ratgeber/homeoffice-pauschale/) ziehst du ab.',
        ],
      },
      {
        title: 'Welche Strecke gilt?',
        text: [
          'Es zählt die kürzeste Straßenverbindung, angefangene Kilometer fallen weg. Eine längere Strecke darfst du nehmen, wenn sie offensichtlich schneller ist und du sie regelmäßig fährst.',
          'Ob du mit dem Auto, dem Rad oder zu Fuß unterwegs bist, macht beim Satz keinen Unterschied.',
        ],
      },
      {
        title: 'Bus und Bahn',
        text: [
          'Ohne Auto sind höchstens {employment.commuting_allowance_cap} Pauschale im Jahr möglich. Haben deine Tickets im ganzen Jahr mehr gekostet als die Pauschale, zählt der höhere Betrag.',
        ],
      },
      {
        title: 'Ab wann bringt der Arbeitsweg etwas?',
        text: [
          'Das Finanzamt zieht bei Angestellten immer {employment.employee_lump_sum} für die Arbeit ab. Erst was darüber liegt, senkt die Steuer.',
          'Bei {derived.commute_worth_days} Tagen im Büro reicht dafür 2026 allein der Weg ab {2026:derived.commute_worth_km} Kilometern. Für 2025 waren es {2025:derived.commute_worth_km} Kilometer. Mit [Arbeitsmitteln](/ratgeber/arbeitsmittel/) oder einer [Fortbildung](/ratgeber/fortbildung/) kommst du früher darüber.',
        ],
      },
      {
        title: 'Zahlt dein Chef etwas dazu?',
        text: ['Ein steuerfreies Jobticket und pauschal versteuertes Fahrgeld werden abgezogen. Beides steht auf deiner [Lohnsteuerbescheinigung](/ratgeber/lohnsteuerbescheinigung/) in den Nummern {certificate.17} und {certificate.18}.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.commute}.'] },
    ],
    questions: [
      ['Kann ich Hin- und Rückweg ansetzen?', 'Nein, der Satz gilt für die einfache Entfernung. Die Rückfahrt ist darin schon enthalten.'],
      ['Gilt die Pauschale auch für Mitfahrer?', 'Ja. In einer Fahrgemeinschaft rechnet jeder seinen eigenen Weg. Für die Tage, an denen du nur mitfährst, gilt die Grenze von {employment.commuting_allowance_cap}.'],
    ],
    sources: [law('estg', '9'), law('estg', '9a')],
    related: ['homeoffice-pauschale', 'dienstreise-verpflegung', 'lohnsteuerbescheinigung'],
    checked: CHECKED,
  },
  {
    slug: 'homeoffice-pauschale',
    tab: 'job',
    thing: 'laptop',
    name: 'Homeoffice-Pauschale',
    title: 'Homeoffice-Pauschale 2026: {employment.home_office_daily_rate} am Tag',
    description: 'Für Tage im Homeoffice gibt es eine Pauschale, auch ohne Arbeitszimmer. So viele Tage zählen, und das gilt an Tagen mit Büro.',
    heading: 'Wie viel bringt die Homeoffice-Pauschale?',
    answer: 'Für jeden Tag im Homeoffice zählen {employment.home_office_daily_rate}, höchstens {derived.home_office_max|€} im Jahr. Ein eigenes Arbeitszimmer brauchst du dafür nicht.',
    example: {
      title: 'Lea arbeitet an manchen Tagen zu Hause',
      rows: [
        ['Tage zu Hause', '{example.home_office.days}'],
        ['Pauschale am Tag', '{employment.home_office_daily_rate}'],
        ['Tage im Büro', '{example.home_office.office_days}, {example.home_office.km} Kilometer entfernt'],
      ],
      result: ['Homeoffice-Pauschale', '{example.home_office.amount|€}'],
      text: 'Lea ist ledig und verdient {person.gross} brutto. Mit ihrem Arbeitsweg liegt sie schon über dem Pauschbetrag. Die Homeoffice-Tage senken ihre Steuer für 2026 um {example.home_office.saving|€}.',
    },
    calculator: 'home_office',
    blocks: [
      {
        title: 'Welche Tage zählen?',
        text: [
          'Du hast an dem Tag überwiegend zu Hause gearbeitet und warst nicht im Betrieb. Dann ist es ein Homeoffice-Tag.',
          'Mehr als {employment.home_office_max_days} Tage im Jahr werden nicht angerechnet. Das gilt für 2025 und 2026 gleich.',
        ],
      },
      {
        title: 'Zu Hause und im Büro am selben Tag',
        text: [
          'Dann zählt normalerweise nur der [Arbeitsweg](/ratgeber/pendlerpauschale/). Beides zusammen geht, wenn dir dauerhaft kein anderer Arbeitsplatz zur Verfügung steht. So ist es zum Beispiel bei vielen Lehrkräften.',
        ],
      },
      {
        title: 'Wenn du ein Arbeitszimmer hast',
        text: [
          'Ist das Zimmer der Mittelpunkt deiner ganzen Arbeit, darfst du stattdessen die echten Kosten ansetzen. Oder du nimmst {employment.home_office_room_lump_sum} für das ganze Jahr.',
          'Für dieselbe Zeit gibt es entweder das Zimmer oder die Pauschale am Tag.',
        ],
      },
      {
        title: 'Wann die Tage etwas bringen',
        text: ['Homeoffice-Tage gehören zu den Werbungskosten. Alle zusammen müssen über {employment.employee_lump_sum} liegen, weil das Finanzamt so viel ohnehin abzieht.', 'Auch Schreibtisch und Bildschirm zählen dazu. Mehr steht unter [Arbeitsmittel](/ratgeber/arbeitsmittel/).'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.home_office}. Hast du dauerhaft keinen anderen Arbeitsplatz, ist es die Zeile darunter.'] },
    ],
    questions: [
      ['Brauche ich einen Nachweis?', 'Schreib dir die Tage auf oder heb deinen Kalender auf. Das Finanzamt kann danach fragen.'],
      ['Zählt auch der Küchentisch?', 'Ja. Auf Zimmer und Möbel kommt es bei der Pauschale am Tag nicht an.'],
    ],
    sources: [law('estg', '4'), law('estg', '9'), law('estg', '9a')],
    related: ['pendlerpauschale', 'arbeitsmittel', 'fortbildung'],
    checked: CHECKED,
  },
  {
    slug: 'arbeitsmittel',
    tab: 'job',
    thing: 'toolbox',
    name: 'Arbeitsmittel',
    title: 'Arbeitsmittel absetzen: Laptop, Schreibtisch und Werkzeug',
    description: 'Was du für die Arbeit kaufst, kannst du absetzen. So rechnest du mit privater Nutzung, teuren Sachen und Zuschüssen vom Arbeitgeber.',
    heading: 'Welche Arbeitsmittel kannst du absetzen?',
    answer: 'Alles, was du selbst bezahlt hast und für die Arbeit benutzt, zum Beispiel Laptop, Schreibtisch oder Werkzeug. Nutzt du es auch privat, zählt nur der berufliche Anteil.',
    example: {
      title: 'Lea kauft einen Laptop und einen Bürostuhl',
      rows: [
        ['Laptop', '{example.equipment.laptop|€}'],
        ['davon privat genutzt', '{example.equipment.private|%}'],
        ['Bürostuhl', '{example.equipment.chair|€}'],
      ],
      result: ['Absetzbar im Jahr 2026', '{example.equipment.amount|€}'],
      text: 'Lea ist ledig, verdient {person.gross} brutto und fährt {example.commute.km} Kilometer zur Arbeit. Beides zusammen senkt ihre Steuer um {example.equipment.saving|€}.',
    },
    blocks: [
      {
        title: 'Was alles zählt',
        list: ['Laptop, Bildschirm, Drucker, Tastatur und Software', 'Schreibtisch, Bürostuhl, Lampe und Regal', 'Werkzeug und [Berufskleidung](/ratgeber/arbeitskleidung-waschen/)', 'Fachbücher und Fachzeitschriften'],
      },
      {
        title: 'Sofort oder über mehrere Jahre?',
        text: [
          'Kostet ein Gegenstand ohne Mehrwertsteuer höchstens {employment.low_value_asset_limit_net}, setzt du ihn im Jahr des Kaufs ganz ab. Mit {employment.vat_rates.standard|%} Mehrwertsteuer sind das {derived.asset_limit_gross|€} auf dem Kassenzettel.',
          'Was teurer ist, verteilst du auf die Jahre, in denen man es üblicherweise benutzt. Im ersten Jahr zählen nur die Monate ab dem Kauf.',
          'Für Computer, Zubehör und Software erlaubt das Finanzministerium, sie in einem Jahr abzusetzen. Dort gilt die Grenze also nicht.',
        ],
      },
      {
        title: 'Auch privat benutzt?',
        text: ['Schätz ehrlich, wie viel du den Gegenstand für die Arbeit nutzt. Das Finanzamt will den Anteil nachvollziehen können. Notier dir dafür ein paar normale Wochen lang, wann du den Laptop beruflich brauchst.'],
      },
      {
        title: 'Wenn dein Arbeitgeber etwas zahlt',
        text: ['Hat er dir einen Teil erstattet, setzt du nur den Rest an. Gehört das Gerät der Firma, kannst du nichts absetzen.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.equipment}.', REDUCES] },
    ],
    questions: [
      ['Zählt auch das Handy?', 'Ja, mit dem beruflichen Anteil. Es steht aber nicht auf der Liste der Geräte, die man in einem Jahr absetzen darf. Ist es teurer als die Grenze, verteilst du den Preis.'],
      ['Reicht der Kontoauszug als Beleg?', 'Heb besser die Rechnung auf. Darauf steht, was du gekauft hast.'],
    ],
    sources: [
      law('estg', '9'),
      law('estg', '6'),
      law('estg', '7'),
      ['BMF-Schreiben vom 22.02.2022 zur Nutzungsdauer von Computern', 'https://esth.bundesfinanzministerium.de/esth/2025/B-Anhaenge/Anhang-01/V/inhalt.html'],
    ],
    related: ['homeoffice-pauschale', 'arbeitskleidung-waschen', 'fortbildung'],
    checked: CHECKED,
  },
  {
    slug: 'arbeitskleidung-waschen',
    tab: 'job',
    thing: 'washer',
    name: 'Arbeitskleidung waschen',
    title: 'Arbeitskleidung waschen und absetzen: so rechnest du',
    description: 'Wer Berufskleidung zu Hause wäscht, darf die Kosten schätzen. Mit Beispiel, Rechner und den Werten, die Gerichte schon anerkannt haben.',
    heading: 'Kannst du das Waschen von Arbeitskleidung absetzen?',
    answer: 'Ja, wenn es typische Berufskleidung ist und du sie selbst wäschst. Die Kosten darfst du schätzen, denn eine Rechnung gibt es dafür ja nicht.',
    example: {
      title: 'Lea wäscht ihre Kittel einmal in der Woche',
      rows: [
        ['Wäsche im Jahr', '{example.laundry.kilograms} Kilogramm in {example.laundry.weeks} Wochen'],
        ['Kosten je Kilogramm', '{example.laundry.per_kilogram|€}'],
        ['Menschen im Haushalt', '{example.laundry.household}'],
      ],
      result: ['Waschkosten im Jahr', '{example.laundry.amount|€}'],
      text: 'Lea ist ledig, verdient {person.gross} brutto und liegt mit dem Arbeitsweg schon über dem Pauschbetrag. Das Waschen senkt ihre Steuer für 2026 um {example.laundry.saving|€}.',
    },
    calculator: 'laundry',
    blocks: [
      {
        title: 'Was ist typische Berufskleidung?',
        text: ['Kleidung, die man außerhalb der Arbeit kaum tragen würde.'],
        list: ['Kittel und Kasack', 'Schutzkleidung und Sicherheitsschuhe', 'Uniform', 'Kochjacke oder Robe'],
      },
      {
        title: 'Was nicht zählt',
        text: ['Anzug, Bluse und Jeans gelten als normale Kleidung. Das bleibt auch so, wenn du sie nur im Büro trägst oder dein Chef sie verlangt.'],
      },
      {
        title: 'Kosten je Kilogramm Buntwäsche',
        text: ['Diese Werte stammen aus Erhebungen von Verbraucherverbänden. Ein Finanzgericht hat damit gerechnet. Im Gesetz stehen sie nicht, deshalb kann dein Finanzamt anders schätzen.'],
        table: {
          head: ['Haushalt', 'Waschen', 'Trocknen mit Abluft'],
          rows: [
            ['eine Person', '{laundry.colour_wash.1|€}', '{laundry.vented_dryer.1|€}'],
            ['zwei Personen', '{laundry.colour_wash.2|€}', '{laundry.vented_dryer.2|€}'],
            ['drei Personen', '{laundry.colour_wash.3|€}', '{laundry.vented_dryer.3|€}'],
            ['vier oder mehr', '{laundry.colour_wash.4|€}', '{laundry.vented_dryer.4|€}'],
          ],
        },
      },
      {
        title: 'So hältst du es fest',
        text: ['Schreib auf, wie oft du in der Woche wäschst und wie viele Wochen du gearbeitet hast. Das genügt für die Schätzung. Zahlst du eine Reinigung, zählt die Rechnung.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 gehört der Betrag zu den weiteren Werbungskosten, {line.laundry}. Schreib dazu, was es ist.', REDUCES] },
    ],
    sources: [
      law('estg', '9'),
      law('estg', '12'),
      ['Kosten je Waschgang im Haushalt, Zusammenstellung des IWW', 'https://www.iww.de/quellenmaterial/id/71808'],
    ],
    related: ['arbeitsmittel', 'pendlerpauschale', 'fortbildung'],
    checked: CHECKED,
  },
  {
    slug: 'dienstreise-verpflegung',
    tab: 'job',
    thing: 'train',
    name: 'Dienstreisen',
    title: 'Dienstreise absetzen: Verpflegung {employment.meal_allowance_partial_day} oder {employment.meal_allowance_full_day} am Tag',
    description: 'Verpflegungspauschale und Kilometergeld für Dienstreisen 2025 und 2026. So zählen An- und Abreise, Frühstück im Hotel und Erstattungen.',
    heading: 'Was kannst du bei Dienstreisen absetzen?',
    answer: 'Für Essen zählen {employment.meal_allowance_partial_day} oder {employment.meal_allowance_full_day} am Tag, für das eigene Auto {employment.business_travel_car_rate} je gefahrenem Kilometer. Was dir der Arbeitgeber steuerfrei erstattet, ziehst du ab.',
    example: {
      title: 'Lea besucht Kunden',
      rows: [
        ['Mit dem eigenen Auto', '{example.travel.km} Kilometer, {example.travel.car|€}'],
        ['Eintägige Reisen über {guide.meal_absence_hours} Stunden', '{example.travel.single}'],
        ['Eine Reise mit zwei Nächten', 'An- und Abreise und ein ganzer Tag'],
        ['Verpflegung zusammen', '{example.travel.meals|€}'],
      ],
      result: ['Absetzbar', '{example.travel.amount|€}'],
      text: 'Die Firma erstattet ihr nichts. Lea ist ledig, verdient {person.gross} brutto und fährt {example.commute.km} Kilometer zur Arbeit. Die Reisen senken ihre Steuer für 2026 um {example.travel.saving|€}.',
    },
    calculator: 'travel',
    blocks: [
      {
        title: 'Verpflegung in Deutschland',
        table: {
          head: ['Tag', 'Pauschale'],
          rows: [
            ['Mehr als {guide.meal_absence_hours} Stunden unterwegs', '{employment.meal_allowance_partial_day}'],
            ['Anreise oder Abreise mit Übernachtung', '{employment.meal_allowance_partial_day}'],
            ['Ganzer Tag unterwegs', '{employment.meal_allowance_full_day}'],
          ],
        },
        text: ['Die Stunden zählen ab der Abfahrt zu Hause oder im Betrieb. Belege fürs Essen brauchst du nicht. Im Ausland gelten für jedes Land eigene Beträge.'],
      },
      {
        title: 'Wenn du Essen bekommst',
        text: ['Zahlt dein Arbeitgeber das Hotelfrühstück, fallen {derived.breakfast_cut|€} weg. Für ein Mittagessen oder Abendessen sind es jeweils {derived.main_meal_cut|€}.'],
      },
      {
        title: 'Fahrt und Hotel',
        text: [
          'Mit dem eigenen Auto zählen {employment.business_travel_car_rate} für jeden gefahrenen Kilometer, also hin und zurück. Mit dem Motorrad sind es {employment.motorcycle_travel_rate}.',
          'Bahn, Flug, Hotel und Parken setzt du mit dem an, was du bezahlt hast.',
        ],
      },
      {
        title: 'Länger am selben Ort',
        text: ['Arbeitest du länger am selben auswärtigen Ort, gibt es die Verpflegungspauschale nur für die ersten {guide.meal_same_place_months} Monate. Nach einer Pause von mindestens {guide.meal_restart_weeks} Wochen beginnt die Zeit neu.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 gehören die Fahrtkosten in {line.travel}. Die Tage beginnen bei {line.meals}.', REDUCES] },
    ],
    questions: [
      ['Gilt das auch für den Weg ins Büro?', 'Nein. Für den Weg zu deinem festen Arbeitsort gilt die [Pendlerpauschale](/ratgeber/pendlerpauschale/).'],
      ['Mein Arbeitgeber zahlt weniger als die Pauschale. Und nun?', 'Den Unterschied kannst du absetzen. Trag die ganze Reise ein und dazu, was du erstattet bekommen hast.'],
    ],
    sources: [law('estg', '9'), law('estg', '4')],
    related: ['pendlerpauschale', 'fortbildung', 'lohnsteuerbescheinigung'],
    checked: CHECKED,
  },
  {
    slug: 'fortbildung',
    tab: 'job',
    thing: 'cap',
    name: 'Fortbildung',
    title: 'Fortbildung absetzen: Kurs, Prüfung, Fahrt und Bücher',
    description: 'Kosten für Kurse, Meisterschule oder zweites Studium kannst du absetzen. Was zählt und was bei der ersten Ausbildung anders ist.',
    heading: 'Welche Kosten einer Fortbildung zählen?',
    answer: 'Du kannst alles absetzen, was du selbst für die Fortbildung bezahlst: Kurs, Prüfung, Bücher und Fahrten. Sie muss mit deinem jetzigen oder künftigen Beruf zu tun haben.',
    example: {
      title: 'Lea macht einen Kurs für die Arbeit',
      rows: [
        ['Kursgebühr', '{example.training.fee|€}'],
        ['Fachbücher', '{example.training.books|€}'],
      ],
      result: ['Absetzbar', '{example.training.amount|€}'],
      text: 'Lea ist ledig, verdient {person.gross} brutto und fährt {example.commute.km} Kilometer zur Arbeit. Der Kurs senkt ihre Steuer für 2026 um {example.training.saving|€}.',
    },
    blocks: [
      {
        title: 'Was zählt',
        list: ['Kursgebühren und Prüfungsgebühren', 'Bücher, Kopien und anderes Lernmaterial', 'Fahrten zum Kurs und Übernachtungen', 'Essen unterwegs mit den [Pauschalen für Dienstreisen](/ratgeber/dienstreise-verpflegung/)'],
      },
      {
        title: 'Was du vorher abziehst',
        text: ['Erstattungen vom Arbeitgeber und steuerfreie Zuschüsse, zum Beispiel von der Arbeitsagentur, ziehst du von den Kosten ab.'],
      },
      {
        title: 'Erste Ausbildung und erstes Studium',
        text: [
          'Hier gilt eine eigene Regel. Die Kosten zählen nur als Sonderausgaben, bis {special-expenses.vocational_training_cap} im Jahr. In Jahren ohne steuerpflichtiges Einkommen bringen sie nichts.',
          'Hast du schon einen Abschluss oder bekommst du in der Ausbildung Lohn, sind es Werbungskosten ohne diese Grenze. Ein Master nach dem Bachelor gehört dazu.',
        ],
      },
      {
        title: 'Noch kein Einkommen?',
        text: ['Beim zweiten Studium können die Kosten als Verlust festgestellt werden. Der Verlust senkt dann deine Steuer in den ersten Berufsjahren. Dafür brauchst du für jedes Jahr eine Steuererklärung.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.training}.', REDUCES] },
    ],
    questions: [['Zählt ein Sprachkurs?', 'Ja, wenn du die Sprache im Beruf brauchst. Ein Kurs für den Urlaub zählt nicht.']],
    sources: [law('estg', '9'), law('estg', '10'), law('estg', '10d')],
    related: ['arbeitsmittel', 'dienstreise-verpflegung', 'abgabefristen'],
    checked: CHECKED,
  },
  {
    slug: 'umzugskosten',
    tab: 'job',
    thing: 'truck',
    name: 'Umzug',
    title: 'Umzugskosten absetzen: Pauschale und echte Kosten',
    description: 'Wer wegen der Arbeit umzieht, kann Transport und doppelte Miete absetzen und bekommt eine Pauschale dazu. Auch ein privater Umzug zählt.',
    heading: 'Kannst du deinen Umzug absetzen?',
    answer: 'Ja, bei einem Umzug wegen der Arbeit zählen die Kosten als Werbungskosten, und eine Pauschale von {employment.moving_amounts.2024_03_01.entitled|€} kommt dazu. Bei einem privaten Umzug bekommst du {reductions.household_reduction_rate} der Arbeitskosten zurück.',
    example: {
      title: 'Lea zieht allein für einen neuen Job um',
      rows: [
        ['Umzugsfirma', '{example.moving.transport|€}'],
        ['Doppelte Miete', '{example.moving.rent|€}'],
        ['Pauschale', '{employment.moving_amounts.2024_03_01.entitled|€}'],
      ],
      result: ['Absetzbar', '{example.moving.amount|€}'],
      text: 'Lea ist ledig, verdient {person.gross} brutto und hat {example.commute.km} Kilometer Arbeitsweg. Der Umzug senkt ihre Steuer für 2026 um {example.moving.saving|€}.',
    },
    blocks: [
      {
        title: 'Wann ist es ein Umzug wegen der Arbeit?',
        list: ['Du fängst an einem anderen Ort eine neue Stelle an.', 'Dein Arbeitgeber versetzt dich.', 'Du sparst durch den Umzug jeden Tag mindestens eine Stunde Fahrzeit, hin und zurück zusammen.'],
      },
      {
        title: 'Diese Kosten zählen',
        list: ['Umzugsfirma, Mietwagen und Kartons', 'Fahrten zur Wohnungssuche und zum Umzug', 'Doppelte Miete, solange du die alte Wohnung noch zahlen musst', 'Makler für eine Mietwohnung'],
      },
      {
        title: 'Die Pauschale für alles Kleine',
        text: ['Sie gilt für Umzüge ab März 2024 und deckt Kleinigkeiten wie Trinkgelder und die Ummeldung. Belege dafür brauchst du nicht.'],
        table: {
          head: ['Wer umzieht', 'Pauschale'],
          rows: [
            ['Du selbst', '{employment.moving_amounts.2024_03_01.entitled|€}'],
            ['Jede weitere Person im Haushalt', '{employment.moving_amounts.2024_03_01.other_person|€}'],
            ['Du hattest vorher oder nachher keine eigene Wohnung', '{employment.moving_amounts.2024_03_01.without_dwelling|€}'],
          ],
        },
      },
      {
        title: 'Privat umgezogen',
        text: [
          'Dann zählen die Arbeitskosten der Umzugsfirma als haushaltsnahe Dienstleistung. {reductions.household_reduction_rate} davon werden direkt von deiner Steuer abgezogen. Du brauchst eine Rechnung und musst überwiesen haben.',
          'Mehr dazu steht unter [Handwerker und Haushaltshilfen](/ratgeber/handwerker-haushaltsnahe-dienstleistungen/).',
        ],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 gehört ein Umzug wegen der Arbeit zu den weiteren Werbungskosten, {line.moving}. Ein privater Umzug kommt in {line.services}.'] },
    ],
    questions: [
      ['Mein Arbeitgeber hat etwas bezahlt. Was nun?', 'Zieh ab, was er dir steuerfrei erstattet hat. Den Rest setzt du an.'],
      ['Zählen neue Möbel?', 'Nein. Kleinigkeiten für die neue Wohnung deckt schon die Pauschale ab.'],
    ],
    sources: [
      law('estg', '9'),
      law('estg', '35a'),
      law('bukg_1990', '10'),
      ['BMF-Schreiben vom 28.12.2023 zu den Umzugspauschalen', 'https://lsth.bundesfinanzministerium.de/lsth/2026/B-Anhaenge/Anhang-29/IV/inhalt.html'],
      ['Lohnsteuer-Handbuch 2026, Hinweise zu Umzugskosten', 'https://lsth.bundesfinanzministerium.de/lsth/2026/A-Einkommensteuergesetz/II-Einkommen-2-24b/4-Ueberschuss-d-Einnahmen-ueber-die-Werbungsk-8-9a/Paragraf-9/h-9-9.html'],
      ['BMF-Schreiben vom 09.11.2016 zu § 35a EStG', 'https://esth.bundesfinanzministerium.de/esth/2025/B-Anhaenge/Anhang-27b/II/inhalt.html'],
    ],
    related: ['handwerker-haushaltsnahe-dienstleistungen', 'pendlerpauschale', 'nebenkostenabrechnung'],
    checked: CHECKED,
  },
];
