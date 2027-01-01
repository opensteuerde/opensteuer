import type { Guide } from './guide-types';
import { groups } from './groups';
import { life } from './guides-life';
import { work } from './guides-work';
import { overview, ways } from './ways';

/** Guides explain one rule each, topics speak to a group of people or answer how and when to file. */
const topics = [...groups, ...ways];
export const guides: Guide[] = [...work, ...life, ...topics];
export const isTopic = (slug: string) => topics.some((one) => one.slug === slug);
export const guidePath = (slug: string) => `${isTopic(slug) ? overview.path : '/ratgeber/'}${slug}/`;
export const guideOf = (slug: string): Guide => {
  const guide = guides.find((one) => one.slug === slug);
  if (!guide) throw new Error(`No guide "${slug}"`);
  return guide;
};
/** The shelves of the overview page. */
export const SHELVES: Array<[name: string, tab: string, slugs: string[]]> = [
  ['Arbeit', 'job', ['pendlerpauschale', 'homeoffice-pauschale', 'arbeitsmittel', 'arbeitskleidung-waschen', 'dienstreise-verpflegung', 'fortbildung', 'umzugskosten']],
  ['Wohnen', 'home', ['handwerker-haushaltsnahe-dienstleistungen', 'nebenkostenabrechnung']],
  ['Familie und Gesundheit', 'family', ['kinderbetreuungskosten', 'krankheitskosten']],
  ['Rente und Spenden', 'provision', ['rente-steuererklaerung', 'spenden']],
  ['Die Steuererklärung selbst', 'about', ['abgabefristen', 'elster-steuererklaerung', 'lohnsteuerbescheinigung']],
];
/** The shelves of the page above the topics. */
export const TOPICS: typeof SHELVES = [
  ['Für wen', 'family', ['angestellte', 'pendler', 'viel-unterwegs', 'studium-ausbildung', 'erster-job', 'familien', 'elterngeld-kurzarbeit', 'nebenjob-selbststaendig', 'vermieter', 'krypto-aktien', 'pflegekraefte', 'lehrkraefte']],
  ['Jahr und Abgabe', 'home', ['2026', '2025', 'nachholen', 'online', 'ohne-elster']],
];
