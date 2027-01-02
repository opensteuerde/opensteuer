/** Pages about home, family, health, retirement and the return itself. Compared with the sources named on each page. */
import { certificate } from './figures';
import { law, type Guide } from './guide-types';

const CHECKED = '2027-01-01';
const HOUSEHOLD_LETTER: [string, string] = ['BMF-Schreiben vom 09.11.2016 zu § 35a EStG', 'https://esth.bundesfinanzministerium.de/esth/2025/B-Anhaenge/Anhang-27b/II/inhalt.html'];
const REGISTER: [string, string] = ['Mein ELSTER, Konto anlegen', 'https://www.elster.de/eportal/registrierung-auswahl'];

/** What the numbers of the wage tax certificate are good for. */
const ABOUT: Record<string, string> = {
  '3': 'Dein Jahresbrutto. Damit beginnt die ganze Rechnung.',
  '4': 'So viel Steuer hat dein Arbeitgeber schon für dich gezahlt.',
  '5': 'Steht oft leer, weil ihn nur noch wenige zahlen.',
  '6': 'Nur ausgefüllt, wenn du in der Kirche bist.',
  '10': 'Zum Beispiel eine Abfindung. Sie wird milder besteuert.',
  '15': 'Zum Beispiel Kurzarbeitergeld. Es ist steuerfrei, erhöht aber den Steuersatz.',
  '17': 'Zum Beispiel das Jobticket. Wird vom [Arbeitsweg](/ratgeber/pendlerpauschale/) abgezogen.',
  '18': 'Fahrgeld vom Arbeitgeber. Wird auch vom Arbeitsweg abgezogen.',
  '20': 'Was du bei [Dienstreisen](/ratgeber/dienstreise-verpflegung/) fürs Essen bekommen hast.',
  '22a': 'Der Anteil deines Arbeitgebers an der Rentenversicherung.',
  '23a': 'Dein eigener Anteil an der Rentenversicherung.',
  '25': 'Dein Beitrag zur Krankenkasse.',
  '26': 'Dein Beitrag zur Pflegeversicherung.',
  '27': 'Dein Beitrag zur Arbeitslosenversicherung.',
};

export const life: Guide[] = [
  {
    slug: 'handwerker-haushaltsnahe-dienstleistungen',
    tab: 'home',
    thing: 'roller',
    name: 'Handwerker und Haushaltshilfen',
    title: 'Handwerker und haushaltsnahe Dienstleistungen absetzen',
    description: 'Für Handwerker, Putzhilfe und Gartenpflege geht ein Teil der Arbeitskosten direkt von der Steuer ab. Mit Grenzen, Beispiel und Rechner.',
    heading: 'Wie viel bekommst du für Handwerker und Haushaltshilfen zurück?',
    answer: '{reductions.household_reduction_rate} der Arbeitskosten werden direkt von deiner Steuer abgezogen. Bei Handwerkern sind das höchstens {reductions.craftsmen_cap} im Jahr, bei Putzhilfe oder Gärtner höchstens {reductions.household_services_cap}.',
    example: {
      title: 'Lea lässt ihre Wohnung streichen',
      rows: [
        ['Arbeit und Anfahrt', '{example.craftsmen.labour|€}'],
        ['Farbe und Material', '{example.craftsmen.material|€}, zählt nicht'],
        ['Anteil', '{reductions.household_reduction_rate}'],
      ],
      result: ['Weniger Steuer', '{example.craftsmen.saving|€}'],
      text: 'Dieser Betrag geht von der Steuer selbst ab. Dein Steuersatz spielt dabei keine Rolle.',
    },
    calculator: 'household',
    blocks: [
      {
        title: 'Die Grenzen im Jahr',
        text: ['Die drei Gruppen gelten nebeneinander. Für 2025 und 2026 sind die Beträge gleich.'],
        table: {
          head: ['Wofür', 'Kosten bis', 'Steuer höchstens'],
          rows: [
            ['Handwerker', '{derived.craftsmen_labour_max|€}', '{reductions.craftsmen_cap}'],
            ['Putzhilfe, Garten, Pflege', '{derived.household_services_max|€}', '{reductions.household_services_cap}'],
            ['Minijob im Haushalt', 'je nach Lohn', '{reductions.household_minijob_cap}'],
          ],
        },
      },
      {
        title: 'Was zu welcher Gruppe gehört',
        list: [
          'Handwerker: streichen, Bad erneuern, Heizung warten, Schornsteinfeger, Waschmaschine reparieren',
          'Dienstleistungen: putzen, Fenster putzen, Rasen mähen, Winterdienst, Pflege, Umzugsfirma beim privaten Umzug',
        ],
      },
      {
        title: 'Darauf kommt es an',
        list: [
          'Es zählen nur Arbeit, Anfahrt und Maschinen. Material zählt nicht.',
          'Du hast eine Rechnung und hast überwiesen. Bar bezahltes Geld wird nicht anerkannt.',
          'Die Arbeit war in deinem Haushalt, auch in der EU. Ein Neubau zählt nicht.',
          'Es gab dafür keine öffentliche Förderung.',
        ],
      },
      {
        title: 'Auch ohne eigene Rechnung',
        text: ['Hausmeister, Treppenreinigung und Schornsteinfeger bezahlst du als Mieter über die Nebenkosten mit. Wie du sie findest, steht unter [Nebenkostenabrechnung](/ratgeber/nebenkostenabrechnung/).'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 kommen Handwerker in {line.craftsmen}. Für Dienstleistungen ist es {line.services}.'] },
    ],
    questions: [
      ['Was, wenn auf der Rechnung nur eine Gesamtsumme steht?', 'Bitte den Betrieb, die Arbeitskosten getrennt auszuweisen. Ohne diese Angabe kannst du sie nicht ansetzen.'],
      ['In welches Jahr gehört die Rechnung?', 'In das Jahr, in dem du überwiesen hast.'],
      ['Bekomme ich das Geld auch, wenn ich keine Steuer zahle?', 'Nein. Der Abzug geht nur bis null. Was übrig bleibt, verfällt.'],
    ],
    sources: [law('estg', '35a'), HOUSEHOLD_LETTER],
    related: ['nebenkostenabrechnung', 'umzugskosten', 'kinderbetreuungskosten'],
    checked: CHECKED,
  },
  {
    slug: 'nebenkostenabrechnung',
    tab: 'home',
    thing: 'flats',
    name: 'Nebenkostenabrechnung',
    title: 'Nebenkostenabrechnung in der Steuererklärung absetzen',
    description: 'Auch als Mieter kannst du Hausmeister, Treppenreinigung und Schornsteinfeger absetzen. So findest du die Beträge in deiner Abrechnung.',
    heading: 'Was kannst du aus der Nebenkostenabrechnung absetzen?',
    answer: 'Zum Beispiel Hausmeister, Treppenreinigung, Gartenpflege und Schornsteinfeger. {reductions.household_reduction_rate} deines Anteils an den Arbeitskosten gehen direkt von deiner Steuer ab.',
    example: {
      title: 'Lea wohnt zur Miete',
      rows: [
        ['Ihr Anteil am Hausmeister', '{example.service_charges.caretaker|€}'],
        ['Treppenreinigung', '{example.service_charges.stairs|€}'],
        ['Schornsteinfeger', '{example.service_charges.chimney|€}'],
      ],
      result: ['Weniger Steuer', '{example.service_charges.saving|€}'],
      text: 'Alle drei Beträge stehen auf ihrer Abrechnung. Eine Bescheinigung der Hausverwaltung genügt als Nachweis.',
    },
    blocks: [
      {
        title: 'Diese Posten zählen',
        table: {
          head: ['Posten', 'Gruppe'],
          rows: [
            ['Hausmeister, Treppenreinigung, Garten, Winterdienst', 'Dienstleistung'],
            ['Schornsteinfeger, Wartung von Heizung und Aufzug', 'Handwerker'],
          ],
        },
        text: ['Die Gruppe ist wichtig, weil jede [ihre eigene Grenze](/ratgeber/handwerker-haushaltsnahe-dienstleistungen/) hat.'],
      },
      {
        title: 'Diese nicht',
        text: ['Müllabfuhr, Hausverwaltung, Grundsteuer, Versicherung und alles, was du verbrauchst, also Wasser, Strom und Heizöl.'],
      },
      {
        title: 'So gehst du vor',
        steps: [
          ['Abrechnung holen', 'Manche Verwaltungen legen eine Seite zu § 35a EStG bei. Darauf steht dein Anteil schon fertig.'],
          ['Sonst nachfragen', 'Bitte um eine Bescheinigung über die haushaltsnahen Leistungen. Ein kurzer Satz per E-Mail reicht.'],
          ['Beträge eintragen', 'Trenn dabei Dienstleistungen und Handwerker.'],
        ],
      },
      {
        title: 'Welches Jahr?',
        text: ['Die Abrechnung kommt oft erst ein Jahr später. Du darfst sie in dem Jahr ansetzen, in dem du sie bekommen hast.'],
      },
      {
        title: 'Auch in der eigenen Wohnung',
        text: ['Als Eigentümer findest du die Beträge in der Jahresabrechnung der Hausverwaltung.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 kommen die Dienstleistungen in {line.services}. Für Handwerker ist es {line.craftsmen}.'] },
    ],
    questions: [['Ich habe noch keine Abrechnung. Soll ich warten?', 'Das musst du nicht. Nimm die letzte, die du bekommen hast, sofern du sie noch nicht angesetzt hast.']],
    sources: [law('estg', '35a'), HOUSEHOLD_LETTER],
    related: ['handwerker-haushaltsnahe-dienstleistungen', 'umzugskosten', 'abgabefristen'],
    checked: CHECKED,
  },
  {
    slug: 'kinderbetreuungskosten',
    tab: 'family',
    thing: 'blocks',
    name: 'Kinderbetreuung',
    title: 'Kinderbetreuungskosten absetzen: Kita, Tagesmutter, Hort',
    description: 'Von Kita, Tagesmutter und Hort zählen {derived.childcare_percent|%} der Kosten. Mit Höchstbetrag, Beispiel und Rechner für 2025 und 2026.',
    heading: 'Wie viel zählt von den Kosten für die Kita?',
    answer: '{derived.childcare_percent|%} der Betreuungskosten senken dein Einkommen, höchstens {special-expenses.childcare_cap_per_child} im Jahr und Kind. Das Kind muss jünger als {special-expenses.childcare_age_limit|#} Jahre sein und bei dir leben.',
    example: {
      title: 'Ein Paar mit einem Kind in der Kita',
      rows: [
        ['Kita im Monat', '{example.childcare.monthly|€}'],
        ['im ganzen Jahr', '{example.childcare.costs|€}'],
        ['davon zählen', '{derived.childcare_percent|%}'],
      ],
      result: ['Absetzbar', '{example.childcare.amount|€}'],
      text: 'Die beiden geben die Steuererklärung zusammen ab. Einer verdient {person.gross} brutto, der andere nichts. Sie zahlen für 2026 {example.childcare.saving|€} weniger Steuern.',
    },
    calculator: 'childcare',
    blocks: [
      {
        title: 'Was zählt',
        list: ['Kita, Kindergarten und Krippe', 'Tagesmutter, Babysitter und Au-pair, soweit sie dein Kind betreuen', 'Hort und Betreuung nach der Schule'],
      },
      {
        title: 'Was nicht zählt',
        text: ['Das Essen in der Kita, Nachhilfe, Musikschule und Sportverein gehören nicht dazu. Bitte die Kita um eine Aufstellung, wenn Essen und Betreuung zusammen abgebucht werden.'],
      },
      {
        title: 'Rechnung und Überweisung',
        text: ['Du brauchst eine Rechnung oder den Gebührenbescheid und musst überwiesen haben. Bar bezahlte Betreuung wird nicht anerkannt.', 'Zahlt dein Arbeitgeber einen steuerfreien Zuschuss zur Kita, ziehst du ihn vorher ab.'],
      },
      {
        title: 'Wenn ihr getrennt lebt',
        text: ['Abziehen kann, wer das Kind bei sich wohnen hat und die Betreuung bezahlt. Habt ihr beide bezahlt, teilt ihr den Höchstbetrag in der Regel je zur Hälfte.'],
      },
      {
        title: 'Kinder mit Behinderung',
        text: ['Kann sich dein Kind nicht selbst versorgen und bestand die Behinderung schon in jungen Jahren, gilt die Altersgrenze nicht.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.childcare}. Jedes Kind bekommt ein eigenes Formular.'] },
    ],
    questions: [['Zählt die Oma?', 'Ja, wenn ihr das wie mit Fremden vereinbart habt und du ihr Geld überweist. Auch erstattete Fahrtkosten können zählen.']],
    sources: [law('estg', '10')],
    related: ['handwerker-haushaltsnahe-dienstleistungen', 'krankheitskosten', 'elster-steuererklaerung'],
    checked: CHECKED,
  },
  {
    slug: 'krankheitskosten',
    tab: 'health',
    thing: 'tooth',
    name: 'Krankheitskosten',
    title: 'Krankheitskosten absetzen: ab wann es sich lohnt',
    description: 'Zahnersatz, Brille und Zuzahlungen kannst du absetzen, aber erst über deiner zumutbaren Belastung. Hier rechnest du sie aus.',
    heading: 'Ab wann kannst du Krankheitskosten absetzen?',
    answer: 'Sobald deine Kosten im Jahr höher sind als deine zumutbare Belastung. Sie liegt je nach Einkommen und Familie zwischen {burdens.reasonable_burden_rates.three_or_more_children.0|%} und {burdens.reasonable_burden_rates.no_children_basic.2|%} deiner Einkünfte.',
    example: {
      title: 'Lea bekommt ein Implantat und eine Brille',
      rows: [
        ['Implantat, ihr Anteil', '{example.illness.implant|€}'],
        ['Brille', '{example.illness.glasses|€}'],
        ['zumutbare Belastung', '{example.illness.own|€}'],
      ],
      result: ['Absetzbar', '{example.illness.amount|€}'],
      text: 'Lea ist ledig, hat keine Kinder und Einkünfte von {example.illness.income|€}. Der Rest senkt ihre Steuer für 2026 um {example.illness.saving|€}.',
    },
    calculator: 'illness',
    blocks: [
      {
        title: 'So hoch ist die zumutbare Belastung',
        text: ['Der höhere Satz gilt jeweils nur für den Teil deiner Einkünfte, der in der Spalte liegt.'],
        table: {
          head: ['Familie', 'bis {burdens.reasonable_burden_income_thresholds.0|€}', 'bis {burdens.reasonable_burden_income_thresholds.1|€}', 'darüber'],
          rows: [
            ['ohne Kinder, allein', ...['0', '1', '2'].map((i) => `{burdens.reasonable_burden_rates.no_children_basic.${i}|%}`)],
            ['ohne Kinder, als Paar zusammen', ...['0', '1', '2'].map((i) => `{burdens.reasonable_burden_rates.no_children_splitting.${i}|%}`)],
            ['ein Kind oder zwei Kinder', ...['0', '1', '2'].map((i) => `{burdens.reasonable_burden_rates.one_or_two_children.${i}|%}`)],
            ['drei Kinder oder mehr', ...['0', '1', '2'].map((i) => `{burdens.reasonable_burden_rates.three_or_more_children.${i}|%}`)],
          ],
        },
      },
      {
        title: 'Was zählt',
        list: ['Zahnarzt, Zahnersatz und Kieferorthopädie', 'Brille, Hörgerät und andere Hilfsmittel', 'Zuzahlungen im Krankenhaus und für Rezepte', 'Arznei und Physiotherapie, wenn sie verordnet wurden', 'Fahrten zur Ärztin und zur Behandlung'],
      },
      {
        title: 'Rezept nicht vergessen',
        text: [
          'Medikamente ohne Verordnung zählen nicht, auch wenn sie geholfen haben. Lass dir ein Rezept geben, bevor du sie kaufst.',
          'Für Kuren, manche Therapien und Verfahren, die nicht allgemein anerkannt sind, brauchst du vorher ein Attest vom Amtsarzt oder vom Medizinischen Dienst.',
        ],
      },
      {
        title: 'Alles in ein Jahr legen',
        text: ['Es zählt das Jahr, in dem du bezahlst. Sind zwei teure Behandlungen geplant, kann es helfen, beide im selben Jahr zu bezahlen. So kommst du eher über die zumutbare Belastung.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.illness}. Was die Kasse oder eine Zusatzversicherung erstattet hat, kommt in die Spalte daneben.'] },
    ],
    questions: [['Muss ich die zumutbare Belastung selbst abziehen?', 'Nein. Trag alle Kosten ein, das Finanzamt zieht sie ab. Auch opensteuer rechnet sie selbst aus.']],
    sources: [law('estg', '33'), law('estdv_1955', '64')],
    related: ['rente-steuererklaerung', 'kinderbetreuungskosten', 'spenden'],
    checked: CHECKED,
  },
  {
    slug: 'spenden',
    tab: 'provision',
    thing: 'tin',
    name: 'Spenden',
    title: 'Spenden absetzen: bis {guide.donation_simple_proof_limit} reicht der Kontoauszug',
    description: 'Spenden senken dein Einkommen, Parteispenden direkt die Steuer. Diese Nachweise brauchst du, und so viel zählt 2025 und 2026.',
    heading: 'Wie kannst du Spenden absetzen?',
    answer: 'Spenden an gemeinnützige Vereine senken dein Einkommen, bis zu {special-expenses.donations_cap_rate} deiner gesamten Einkünfte. Bis {guide.donation_simple_proof_limit} je Spende genügt ein vereinfachter Nachweis, zum Beispiel der Kontoauszug.',
    example: {
      title: 'Lea spendet für ein Tierheim',
      rows: [['Spende im Jahr', '{example.donation.donation|€}']],
      result: ['Weniger Steuer', '{example.donation.saving|€}'],
      text: 'Lea ist ledig und verdient {person.gross} brutto. Gerechnet ist das Jahr 2026.',
    },
    blocks: [
      {
        title: 'Welchen Nachweis brauchst du?',
        text: [
          'Ist die Spende höher als {guide.donation_simple_proof_limit}, brauchst du eine Zuwendungsbestätigung. Die meisten Vereine schicken sie Anfang des Jahres von selbst.',
          'Darunter reicht die Buchung auf dem Konto. Bei einem Verein hebst du dazu seinen Beleg auf, auf dem der Zweck und die Steuerbefreiung stehen. Viele haben ihn auf der Website.',
          'Schick die Nachweise erst mit, wenn das Finanzamt danach fragt.',
        ],
      },
      {
        title: 'Mitgliedsbeiträge',
        text: ['Beiträge für soziale oder kirchliche Zwecke und für Naturschutz zählen auch. Der Beitrag für Sportverein, Chor oder Kleingarten zählt nicht, eine Spende an denselben Verein schon.'],
      },
      {
        title: 'Spenden an Parteien',
        text: [
          '{reductions.party_donation_reduction_rate} davon gehen direkt von deiner Steuer ab. 2026 gilt das für Spenden und Beiträge bis {2026:derived.party_donation_max|€}, 2025 waren es {2025:derived.party_donation_max|€}. Für Paare mit gemeinsamer Steuererklärung gilt das Doppelte.',
          'Was darüber liegt, zählt bis zur gleichen Höhe noch einmal als Sonderausgabe.',
        ],
      },
      {
        title: 'Ab wann bringt es etwas?',
        text: ['Für Sonderausgaben zieht das Finanzamt immer {special-expenses.special_expenses_lump_sum} ab. Zahlst du keine Kirchensteuer und hast du keine anderen Sonderausgaben, zählt erst, was darüber liegt.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Im Formular für 2025 ist das die {line.donation}.'] },
    ],
    questions: [
      ['Zählen auch Sachen, die ich verschenke?', 'Ja, mit dem Wert, den sie noch hatten. Dafür brauchst du immer eine Zuwendungsbestätigung.'],
      ['Zählt Geld für ein Crowdfunding?', 'Nur, wenn es an eine gemeinnützige Organisation geht. Geld an eine Privatperson ist keine Spende.'],
    ],
    sources: [law('estg', '10b'), law('estg', '34g'), law('estdv_1955', '50')],
    related: ['krankheitskosten', 'rente-steuererklaerung', 'elster-steuererklaerung'],
    checked: CHECKED,
  },
  {
    slug: 'rente-steuererklaerung',
    tab: 'provision',
    thing: 'armchair',
    person: 'rente',
    name: 'Steuererklärung in der Rente',
    title: 'Steuererklärung als Rentner: wann du sie abgeben musst',
    description: 'Ab wann du mit Rente eine Steuererklärung brauchst, wie viel davon steuerpflichtig ist und was du absetzen kannst. Mit Beispiel für 2026.',
    heading: 'Musst du mit Rente eine Steuererklärung machen?',
    answer: 'Ja, wenn deine Einkünfte im Jahr höher sind als der Grundfreibetrag. Für 2026 sind das {2026:tariff.basic_allowance}, für 2025 {2025:tariff.basic_allowance}.',
    example: {
      title: 'Karl ist seit {example.pension.start} in Rente',
      rows: [
        ['Rente im Monat', '{example.pension.monthly|€}'],
        ['im ganzen Jahr', '{example.pension.annual|€}'],
        ['Einkünfte daraus', '{example.pension.income|€}'],
        ['Krankenkasse und Pflege', '{example.pension.insurance|€}'],
      ],
      result: ['Steuer für 2026', '{example.pension.tax|€}'],
      text: 'Karl ist ledig und hat sonst kein Einkommen. Setzt er noch Posten aus seiner [Nebenkostenabrechnung](/ratgeber/nebenkostenabrechnung/) an, zahlt er {example.pension.after|€}.',
    },
    blocks: [
      {
        title: 'Wie viel von der Rente zählt?',
        text: [
          'Das hängt vom Jahr ab, in dem deine Rente begonnen hat. Der steuerfreie Rest wird einmal als Betrag festgelegt und bleibt dann gleich. Spätere Erhöhungen zählen deshalb ganz.',
          'Vom steuerpflichtigen Teil gehen mindestens {pensions.pension_lump_sum} für Werbungskosten ab.',
        ],
        table: {
          head: ['Beginn der Rente', 'steuerpflichtig'],
          rows: [
            ['2020', '{pensions.statutory_taxable_share.2020|%}'],
            ['2022', '{pensions.statutory_taxable_share.2022|%}'],
            ['2024', '{pensions.statutory_taxable_share.2024|%}'],
            ['2025', '{pensions.statutory_taxable_share.2025|%}'],
            ['2026', '{pensions.statutory_taxable_share.2026|%}'],
          ],
        },
      },
      {
        title: 'Was zu den Einkünften gehört',
        text: ['Neben der gesetzlichen Rente zählen auch Betriebsrente, Miete und Lohn aus einem Nebenjob. Bei Paaren mit gemeinsamer Erklärung gilt der doppelte Grundfreibetrag.'],
      },
      {
        title: 'Das kannst du absetzen',
        list: [
          'Beiträge zur Krankenkasse und Pflegeversicherung',
          '[Krankheitskosten](/ratgeber/krankheitskosten/) über der zumutbaren Belastung',
          '[Handwerker, Putzhilfe und Gartenpflege](/ratgeber/handwerker-haushaltsnahe-dienstleistungen/)',
          '[Spenden](/ratgeber/spenden/) und Kirchensteuer',
        ],
      },
      {
        title: 'Welche Papiere du brauchst',
        text: ['Die Rentenversicherung schickt dir auf Wunsch jedes Jahr eine Aufstellung für die Steuererklärung. Bestellst du sie einmal, kommt sie danach von selbst. Die Zahlen hat das Finanzamt schon elektronisch.'],
      },
      { title: 'Wo trägst du das ein?', text: ['Die Rente gehört in die {line.pension}. Die Nummer der Zeile ist aus dem Formular für 2025.'] },
    ],
    questions: [
      ['Ich bekomme einen Brief vom Finanzamt. Was heißt das?', 'Das Finanzamt kennt deine Rente und rechnet damit, dass du Steuern zahlen musst. Gib die Erklärung bis zu dem Tag ab, der im Brief steht.'],
      ['Heißt Abgeben auch, dass ich zahlen muss?', 'Nein. Nach Abzug von Krankenkasse und anderen Ausgaben bleibt oft nichts zu zahlen. Die Erklärung musst du dann trotzdem machen.'],
    ],
    sources: [law('estg', '22'), law('estdv_1955', '56'), law('estg', '32a')],
    related: ['krankheitskosten', 'abgabefristen', 'handwerker-haushaltsnahe-dienstleistungen'],
    checked: CHECKED,
  },
  {
    slug: 'abgabefristen',
    tab: 'about',
    thing: 'calendar',
    name: 'Abgabefristen',
    title: 'Steuererklärung: Abgabefristen für 2023 bis 2026',
    description: 'Bis wann musst du die Steuererklärung abgeben, und wie lange geht es freiwillig zurück? Alle Termine für 2023 bis 2026 in einer Tabelle.',
    heading: 'Bis wann musst du die Steuererklärung abgeben?',
    answer: 'Musst du abgeben, ist der letzte Tag für 2025 der {2025:deadline.mandatory} und für 2026 der {2026:deadline.mandatory}. Gibst du freiwillig ab, hast du {filing.voluntary_years|#} Jahre Zeit.',
    blocks: [
      {
        title: 'Alle Termine',
        text: ['Fällt der letzte Tag auf ein Wochenende oder einen Feiertag, zählt der nächste Werktag. Das ist in der Tabelle schon berücksichtigt.'],
        table: {
          head: ['Jahr', 'Pflicht', 'freiwillig', 'mit Steuerberatung'],
          rows: ['2026', '2025', '2024', '2023'].map((year) => [year, `{${year}:deadline.mandatory}`, `{${year}:deadline.voluntary}`, `{${year}:deadline.adviser}`]),
        },
      },
      {
        title: 'Wer muss abgeben?',
        text: ['Als Angestellter musst du es, wenn zum Beispiel einer dieser Punkte zutrifft.'],
        list: [
          'Du hattest mehr als {employment.mandatory_assessment_side_income_threshold} Einkünfte neben dem Lohn, zum Beispiel aus Miete.',
          'Du hast mehr als {employment.mandatory_assessment_side_income_threshold} Elterngeld, Arbeitslosengeld, Krankengeld oder Kurzarbeitergeld bekommen.',
          'Du hattest gleichzeitig mehrere Arbeitgeber.',
          'Ihr hattet als Ehepaar die Steuerklassen III und V oder IV mit Faktor.',
          'Du hast dir einen Freibetrag beim Lohn eintragen lassen.',
        ],
      },
      {
        title: 'Selbstständig oder in Rente',
        text: ['Hier kommt es auf die Höhe deiner Einkünfte an. Liegen sie über dem Grundfreibetrag, musst du abgeben. Mehr dazu steht unter [Steuererklärung in der Rente](/ratgeber/rente-steuererklaerung/). Fordert dich das Finanzamt auf, gilt das auf jeden Fall.'],
      },
      {
        title: 'Freiwillig abgeben',
        text: ['Trifft nichts davon zu, entscheidest du selbst. Du kannst dann mehrere Jahre auf einmal nachholen. Kommt dabei eine Nachzahlung heraus, darfst du den Antrag in der Einspruchsfrist zurücknehmen.'],
      },
      {
        title: 'Zu spät dran?',
        text: [
          'Bitte das Finanzamt vor Ablauf der Frist um mehr Zeit. Ein kurzer Brief mit dem Grund genügt, und über Mein ELSTER geht es auch.',
          'Musst du nachzahlen und gibst du mehr als {guide.late_filing_months|#} Monate nach Ende des Jahres ab, kommt ein Zuschlag dazu. Er beträgt {guide.late_filing_rate} der Nachzahlung für jeden angefangenen Monat, mindestens {guide.late_filing_minimum} im Monat. Vorher entscheidet das Finanzamt im Einzelfall.',
        ],
      },
    ],
    questions: [
      ['Ich habe noch nie eine Erklärung gemacht. Ist das schlimm?', 'Musstest du keine abgeben, ist nichts passiert. Warst du verpflichtet, hol es bald nach.'],
      ['Zählt der Tag, an dem ich sie abschicke?', 'Nein. Die Erklärung muss am letzten Tag beim Finanzamt sein. Über Mein ELSTER ist sie sofort dort.'],
    ],
    sources: [law('ao_1977', '149'), law('ao_1977', '169'), law('ao_1977', '152'), law('ao_1977', '109'), law('estg', '46'), law('estdv_1955', '56')],
    related: ['elster-steuererklaerung', 'lohnsteuerbescheinigung', 'rente-steuererklaerung'],
    checked: CHECKED,
  },
  {
    slug: 'elster-steuererklaerung',
    tab: 'about',
    thing: 'application',
    name: 'Mein ELSTER ausfüllen',
    title: 'Mein ELSTER: Steuererklärung Schritt für Schritt eintragen',
    description: 'Vom Konto bei Mein ELSTER bis zur Bestätigung: welches Formular du öffnest, wo die Werte hinkommen und wie du Belege nachreichst.',
    heading: 'Wie gibst du die Steuererklärung bei Mein ELSTER ab?',
    answer: 'Du legst ein kostenloses Konto bei elster.de an, öffnest das Formular für die Einkommensteuer und trägst deine Werte Zeile für Zeile ein. Danach prüfst du alles und schickst es online ab.',
    blocks: [
      {
        title: 'So gehst du vor',
        steps: [
          ['Konto anlegen', 'Mit Personalausweis, PIN und Handy geht das am selben Tag. Ohne Online-Ausweis kommt ein Code per Brief, das dauert oft ein bis zwei Wochen. Du brauchst deine Steuer-ID, sie steht auf der [Lohnsteuerbescheinigung](/ratgeber/lohnsteuerbescheinigung/).'],
          ['Formular öffnen', 'Geh zu „Formulare und Leistungen“, dann „Alle Formulare“. Wähle „Einkommensteuererklärung unbeschränkte Steuerpflicht“ und danach das Jahr.'],
          ['Anlagen auswählen', 'Angestellte brauchen fast immer die Anlage N und die Anlage Vorsorgeaufwand. Für Kinder, Rente oder Handwerker kommen weitere dazu.'],
          ['Werte eintragen', 'Arbeite Anlage für Anlage ab. Was nicht auf dich zutrifft, lässt du leer.'],
          ['Prüfen lassen', 'Mein ELSTER zeigt dir fehlende oder unpassende Angaben. Danach siehst du eine Berechnung, die du mit deinem Ergebnis vergleichen kannst.'],
          ['Abschicken', 'Schick die Erklärung ab und speichere die Bestätigung als PDF.'],
        ],
      },
      {
        title: 'Woher kommen die Werte?',
        text: ['Lohn, Rente und Krankenkasse kennt das Finanzamt meistens schon. In Mein ELSTER kannst du diese Daten abrufen und übernehmen. Arbeitsweg, [Arbeitsmittel](/ratgeber/arbeitsmittel/) und Handwerker musst du selbst eintragen.'],
      },
      {
        title: 'Was opensteuer dabei macht',
        text: ['opensteuer stellt dir einfache Fragen und rechnet daraus die Beträge aus. Am Ende siehst du für jede Anlage, was in welche Zeile gehört. Abschicken musst du selbst, das kann opensteuer nicht.'],
      },
      {
        title: 'Belege',
        text: ['Du schickst erst einmal keine mit. Fragt das Finanzamt danach, reichst du sie mit dem Formular „Belegnachreichung“ nach. Heb sie auf, bis dein Bescheid endgültig ist.'],
      },
      {
        title: 'Lieber auf Papier?',
        text: ['Angestellte und Rentner dürfen die Formulare auch ausdrucken, unterschreiben und mit der Post schicken. Mit Gewinn aus einem Betrieb oder aus selbstständiger Arbeit geht es nur online.'],
      },
    ],
    questions: [
      ['Kostet Mein ELSTER etwas?', 'Nein. Die Seite gehört den Finanzämtern.'],
      ['Kann ich zwischendurch aufhören?', 'Ja. Mein ELSTER speichert Entwürfe. Du findest sie in deinem Konto wieder.'],
      ['Ich habe etwas vergessen. Was jetzt?', 'Schick eine berichtigte Erklärung. Ist der Bescheid schon da, kannst du innerhalb eines Monats Einspruch einlegen.'],
    ],
    sources: [REGISTER, law('estg', '25'), law('ao_1977', '355')],
    related: ['lohnsteuerbescheinigung', 'abgabefristen', 'pendlerpauschale'],
    checked: CHECKED,
  },
  {
    slug: 'lohnsteuerbescheinigung',
    tab: 'job',
    thing: 'certificate',
    name: 'Lohnsteuerbescheinigung',
    title: 'Lohnsteuerbescheinigung verstehen: was in welcher Nummer steht',
    description: 'Die Nummern auf deiner elektronischen Lohnsteuerbescheinigung in einfachen Worten, und was davon in die Steuererklärung gehört.',
    heading: 'Was steht auf der Lohnsteuerbescheinigung?',
    answer: 'Sie fasst dein Arbeitsjahr zusammen: wie viel du verdient hast und was für Steuer und Versicherungen abgezogen wurde. Für die Steuererklärung brauchst du vor allem die Nummern {certificate.3} und {certificate.4}.',
    blocks: [
      {
        title: 'Die wichtigsten Nummern',
        text: ['So heißen sie auf dem Papier, und das bedeuten sie. Steht bei dir nichts, trägst du auch nichts ein.'],
        table: { head: ['Nummer', 'Name', 'Was es ist'], rows: certificate.map(([number]) => [`{certificate.${number}}`, `{label.${number}}`, ABOUT[number] as string]) },
      },
      {
        title: 'Wann bekommst du sie?',
        text: ['Dein Arbeitgeber meldet die Zahlen bis Ende Februar ans Finanzamt. Du bekommst einen Ausdruck oder eine Datei, oft zusammen mit der Abrechnung für Dezember oder Januar. Hast du mitten im Jahr aufgehört, kommt sie früher.'],
      },
      {
        title: 'Mehrere Arbeitgeber',
        text: ['Dann hast du mehrere Bescheinigungen. In opensteuer legst du für jeden Arbeitgeber einen Eintrag an.'],
      },
      {
        title: 'Etwas stimmt nicht?',
        text: ['Vergleich sie mit deiner letzten Gehaltsabrechnung, dort stehen die Summen für das Jahr. Bei einem Fehler muss dein Arbeitgeber eine berichtigte Bescheinigung schicken.'],
      },
      {
        title: 'Wo trägst du die Zahlen ein?',
        text: [
          'Der Lohn gehört in die {line.wage}, so das Formular für 2025. Die Beiträge zu den Versicherungen kommen in die Anlage Vorsorgeaufwand.',
          'In opensteuer kannst du die Bescheinigung auch fotografieren. Das Programm liest die Beträge ab, und du schaust nach, ob sie stimmen.',
        ],
      },
    ],
    questions: [
      ['Ich habe sie verloren. Was nun?', 'Frag in der Personalabteilung nach einem neuen Ausdruck. Die Zahlen kannst du auch in Mein ELSTER abrufen.'],
      ['Gibt es sie auch für einen Minijob?', 'Nein, wenn dein Arbeitgeber die Steuer pauschal bezahlt. Der Lohn gehört dann auch nicht in die Steuererklärung.'],
    ],
    sources: [law('estg', '41b'), law('estg', '3')],
    related: ['elster-steuererklaerung', 'pendlerpauschale', 'abgabefristen'],
    checked: CHECKED,
  },
];
