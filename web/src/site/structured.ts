/** Structured data for search engines. It repeats what the page shows, nothing else. */
import { l } from '../landing/texts';
import type { Guide, Page } from './guide-types';
import { guideOf, guidePath, isTopic } from './guides';
import { GUIDES } from './info';
import { operator } from './operator';
import { plain } from './text';
import { overview as above } from './ways';

type Node = Record<string, unknown>;
const { url, name, email } = operator;
const PUBLISHER = `${url}/#organization`;
const SITE = `${url}/#website`;

const graph = (...nodes: Node[]) => JSON.stringify({ '@context': 'https://schema.org', '@graph': nodes }).replaceAll('<', '\\u003c');

const organization: Node = { '@type': 'Organization', '@id': PUBLISHER, name, url: `${url}/`, logo: `${url}/icon-512.png`, email, ...(operator.source ? { sameAs: [operator.source] } : {}) };

const path = (...steps: Array<[address: string, label: string]>): Node => ({
  '@type': 'BreadcrumbList',
  itemListElement: [['/', 'Start'] as [string, string], ...steps].map(([address, label], i) => ({ '@type': 'ListItem', position: i + 1, name: label, item: `${url}${address}` })),
});

const faq = (questions: string[][]): Node => ({
  '@type': 'FAQPage',
  mainEntity: questions.map(([question = '', answer = '']) => ({ '@type': 'Question', name: plain(question), acceptedAnswer: { '@type': 'Answer', text: plain(answer) } })),
});

export const home = (questions: string[][]) =>
  graph(
    organization,
    { '@type': 'WebSite', '@id': SITE, name: 'opensteuer', url: `${url}/`, inLanguage: 'de', publisher: { '@id': PUBLISHER } },
    {
      '@type': 'SoftwareApplication',
      name: 'opensteuer',
      description: l.lead,
      url: operator.app,
      applicationCategory: 'FinanceApplication',
      operatingSystem: `Web${operator.store ? ', iOS, iPadOS, macOS' : ''}`,
      inLanguage: 'de',
      isAccessibleForFree: true,
      offers: { '@type': 'Offer', price: '0', priceCurrency: 'EUR' },
      publisher: { '@id': PUBLISHER },
      ...(operator.store ? { installUrl: operator.store } : {}),
    },
    faq(questions),
  );

export function guide(one: Guide) {
  const address = guidePath(one.slug);
  const steps = ['elster-steuererklaerung', 'nachholen', 'online'].includes(one.slug) ? one.blocks.find((block) => block.steps)?.steps : undefined;
  const common = { headline: one.heading, description: plain(one.description), inLanguage: 'de', dateModified: one.checked, image: `${url}/bilder/${one.slug}.png`, mainEntityOfPage: `${url}${address}`, author: { '@id': PUBLISHER }, publisher: { '@id': PUBLISHER } };
  return graph(
    organization,
    { '@type': 'Article', ...common, citation: one.sources.map(([, source]) => source) },
    path(isTopic(one.slug) ? [above.path, above.name] : [GUIDES, 'Ratgeber'], [address, one.name]),
    ...(steps ? [{ '@type': 'HowTo', name: one.heading, description: plain(one.answer), step: steps.map(([label, text], i) => ({ '@type': 'HowToStep', position: i + 1, name: label, text: plain(text) })) }] : []),
    ...(one.questions ? [faq(one.questions)] : []),
  );
}

export const info = (page: Page) => graph(organization, { '@type': 'WebPage', name: plain(page.title), description: plain(page.description), url: `${url}${page.path}`, inLanguage: 'de', isPartOf: { '@id': SITE } }, path([page.path, page.name]), ...(page.questions ? [faq(page.questions)] : []));

export const overview = (address: string, label: string, title: string, description: string, slugs: string[], questions?: string[][]) =>
  graph(
    organization,
    {
      '@type': 'CollectionPage',
      name: title,
      description,
      url: `${url}${address}`,
      inLanguage: 'de',
      isPartOf: { '@id': SITE },
      mainEntity: { '@type': 'ItemList', itemListElement: slugs.map((slug, i) => ({ '@type': 'ListItem', position: i + 1, name: guideOf(slug).name, url: `${url}${guidePath(slug)}` })) },
    },
    path([address, label]),
    ...(questions ? [faq(questions)] : []),
  );
