// What somebody tells about a year, as tiles: "Ich pendle, hatte Homeoffice und habe gespendet." Fixed words, no model and
// nothing leaves the device. It only ticks tiles, and the person sees every one of them before anything is stored.

import type { Topic } from '../types';
import { BREAK, wordsOf } from '../voice/numbers';

/** Beginnings of words that name a tile; a `$` stands for the whole word. */
const WORDS: Record<string, string> = {
  employment: 'angestellt|arbeitgeber|gehalt$|lohn$|festanstellung|minijob|teilzeit|vollzeit|beamt|azubi|ausbildungsvertrag',
  commute: 'pendel|pendl|arbeitsweg|fahrtweg|weg zur arbeit|zur arbeit (gefahren|geradelt|gelaufen)|fahre? .*(ins büro|zur arbeit)|jobticket|firmenwagen|dienstwagen|deutschlandticket',
  home_office: 'homeoffice|home office|heimarbeit|zu hause gearbeitet|von zu hause|arbeitszimmer',
  work_costs: 'arbeitsmittel|arbeitskleidung|berufskleidung|werkzeug|fachbuch|fachbücher|laptop|computer|gewerkschaft|bewerbung|fortbildung|weiterbildung|meisterkurs',
  travel: 'dienstreise|geschäftsreise|dienstlich unterwegs|montage|auswärts gearbeitet|kundentermin|messe$|messen$',
  double_household: 'zweitwohnung|zweite wohnung|doppelte haushaltsführung|wochenendpendl',
  severance: 'abfindung',
  civil_servant: 'pension$|pensionär|betriebsrente',
  marriage: 'geheiratet|hochzeit|heirat$|getrennt$|scheidung|geschieden|verwitwet',
  childcare: 'kita|kindergarten|tagesmutter|hort$|krippe|schulgeld|babysitter|kinderbetreuung',
  child_education: 'kind .*(studiert|auswärts|wg$)|(sohn|tochter) .*(studiert|auswärts)',
  child_disability: 'kind .*behindert|kind mit behinderung',
  maintenance_ex: 'unterhalt|exfrau|exmann|ex frau$|ex mann$',
  support: 'eltern unterstützt|angehörige|unterstütze .*(eltern|mutter|vater)|geld für (meine|die) (eltern|mutter)',
  first_training: 'erstausbildung|erststudium|studiengebühr|studium$|studiere$',
  craftsmen: 'handwerker|maler$|renovier|heizungswartung|schornsteinfeger|klempner|elektriker|reparatur|nebenkosten',
  services: 'haushaltshilfe|putzhilfe|putzfrau|reinigungskraft|gärtner|gartenpflege|hausmeister|winterdienst',
  energy: 'gedämmt|dämmung|wärmepumpe|neue fenster|neue heizung|energetisch',
  moving_costs: 'umgezogen|umzug',
  monument: 'denkmal',
  disability: 'schwerbehindert|behindertenausweis|schwerbehinderung|ich .*behinderung|pflegegrad',
  care: 'gepflegt$|pflege .*(mutter|vater|eltern|oma|opa|mann|frau)',
  illness: 'brille|zahnarzt|zahnersatz|zähne$|medikament|krankenhaus|arztkosten|physiotherapie|hörgerät|zuzahlung|kontaktlinsen',
  other_burdens: 'pflegeheim|beerdigung|bestattung|treppenlift|hochwasser',
  private_health: 'privat versichert|privat krankenversichert|pkv$',
  other_insurance: 'haftpflicht|unfallversicherung|berufsunfähigkeit|bu versicherung|zahnzusatz|versicherungen$',
  benefits: 'elterngeld|krankengeld|arbeitslosengeld|arbeitslos$|kurzarbeit|mutterschaftsgeld|elternzeit',
  pension_received: 'rentner|in rente$|bekomme .*rente|rente bekommen',
  riester: 'riester|riestern',
  basis_pension: 'rürup|basisrente|versorgungswerk',
  retirement_savings: 'vermögenswirksam|vl vertrag|bausparen|bausparvertrag',
  donations: 'spende|gespendet|spendet|parteibeitrag|mitgliedsbeitrag',
  volunteer: 'ehrenamt|trainer|übungsleiter|vereinsarbeit',
  church_change: 'kirche .*ausgetreten|aus der kirche|kirchenaustritt',
  capital: 'aktien$|zinsen$|dividende|tagesgeld|festgeld|depot$|wertpapier',
  funds: 'etf$|etfs$|fonds$|fondssparplan',
  private_sales: 'krypto|bitcoin|gold verkauft|ethereum',
  side_services: 'nebenbei verdient|staking',
  rental: 'vermiete|vermietung|mieteinnahm|mieter$',
  business: 'selbständig|selbstständig|freiberuf|gewerbe$|kleingewerbe|freelanc|photovoltaik gewerbe',
  agriculture: 'landwirt|bauernhof|forstwirt',
  abroad: 'ausland$|im ausland|grenzgänger',
};

const PATTERNS = Object.entries(WORDS).map(([topic, words]) => [topic, new RegExp(`(^| )(${words.replaceAll('$', '( |$)')})`)] as const);
const DENIES = /(^| )(kein\p{L}*|nicht|nie|niemals|ohne|weder|noch nie|nichts)( |$)/u;
const PART = /^(und|aber|sowie|sondern|oder|dafür|ausserdem|dann)$/;

export interface Told {
  yes: string[];
  no: string[];
}

/** The tiles named in the text; `no` holds those the person denied. */
export function readYear(topics: Pick<Topic, 'id'>[], text: string): Told {
  const parts: { words: string[]; joined: boolean }[] = [{ words: [], joined: false }];
  for (const word of wordsOf(text)) {
    if (word === BREAK || PART.test(word)) parts.push({ words: [], joined: word === 'und' || word === 'oder' });
    else parts.at(-1)?.words.push(word);
  }
  const offered = new Set(topics.map((topic) => topic.id));
  const said = new Map<string, boolean>();
  let denied = false;
  for (const { words, joined } of parts) {
    if (words.length === 0) continue;
    const part = words.join(' ');
    // "Keine Spenden und Handwerker": a bare word belongs to the denial before it.
    denied = DENIES.test(part) || (denied && joined && words.length === 1);
    for (const [topic, words] of PATTERNS) if (offered.has(topic) && words.test(part)) said.set(topic, !denied);
  }
  const all = [...said.entries()];
  return { yes: all.filter(([, yes]) => yes).map(([id]) => id), no: all.filter(([, yes]) => !yes).map(([id]) => id) };
}
