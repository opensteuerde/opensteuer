/** The pages of the public site: written as HTML at build time, only the start page also runs in the browser. */
import type { ReactNode } from 'react';
import { StaticRouter } from 'react-router';
import { renderToString, renderToStaticMarkup } from 'react-dom/server';
import { GuidePage, InfoPage } from './Article';
import { guidePath, guides, SHELVES, TOPICS } from './guides';
import { Hub, hub, Overview } from './Hub';
import { info, GUIDES, IMPRINT, PRIVACY } from './info';
import { SiteFooter, SiteHeader } from './Layout';
import { Imprint, Missing, Privacy } from './legal';
import { llms, llmsFull } from './llms';
import { operator } from './operator';
import { questions, StartPage } from './StartPage';
import * as structured from './structured';
import { plain } from './text';
import { overview } from './ways';

export type SitePage = {
  file: string;
  path: string;
  title: string;
  description: string;
  html: string;
  /** Written before and after the part that runs in the browser. */
  before?: string;
  after?: string;
  /** The program the page loads; without one it is HTML only. */
  script?: 'main' | 'page';
  index: boolean;
  /** Last change, for the sitemap. */
  changed?: string;
  /** Name of the picture in site/static/bilder. */
  picture?: string;
  data?: string;
};

/** When the pages without a date of their own were last rewritten. */
const REVISED = '2027-01-01';

const still = (node: ReactNode) => renderToStaticMarkup(node);
const start = (location: string) =>
  renderToString(
    <StaticRouter location={location}>
      <StartPage />
    </StaticRouter>,
  );
const all = (shelves: typeof SHELVES) => shelves.flatMap(([, , slugs]) => slugs);
const brand = (title: string) => `${title} | opensteuer`;

export const url = operator.url;

const legal = (): SitePage[] => [
  { file: 'impressum/index.html', path: IMPRINT, title: brand('Impressum'), description: 'Wer opensteuer betreibt und wie du uns erreichst.', html: still(<Imprint />), index: true },
  { file: 'datenschutz/index.html', path: PRIVACY, title: brand('Datenschutz'), description: operator.launched ? 'Welche Daten auf der Website, im Programm und in der App anfallen und wer sie bekommt.' : 'Welche Daten beim Besuch dieser Website anfallen.', html: still(<Privacy />), index: true },
  { file: '404.html', path: '/404.html', title: brand('Seite nicht gefunden'), description: 'Diese Seite gibt es nicht.', html: still(<Missing />), index: false },
];

const before = (): SitePage[] => [
  { file: 'index.html', path: '/', title: 'opensteuer: Steuererklärung kostenlos selbst machen', description: 'opensteuer fragt dich in normalem Deutsch nach deinem Jahr und rechnet mit, wie viel du ungefähr zurückbekommst. Das Programm ist kostenlos und kommt bald.', html: start('/'), script: 'main', index: true },
  ...legal(),
];

const launched = (): SitePage[] => [
  {
    file: 'index.html',
    path: '/',
    title: 'Steuererklärung kostenlos selbst machen | opensteuer',
    description: 'Beantworte einfache Fragen und sieh, was du ungefähr zurückbekommst. Kostenlos, ohne Konto, und deine Angaben bleiben auf deinem Gerät.',
    html: start('/'),
    before: still(<SiteHeader here="/" />),
    after: still(<SiteFooter here="/" />),
    script: 'main',
    index: true,
    changed: REVISED,
    picture: 'start',
    data: structured.home(questions()),
  },
  { file: 'ratgeber/index.html', path: GUIDES, title: brand(hub.title), description: hub.description, html: still(<Hub />), index: true, picture: 'ratgeber', changed: guides.map((guide) => guide.checked).sort().at(-1), data: structured.overview(GUIDES, 'Ratgeber', hub.title, hub.description, all(SHELVES)) },
  { file: 'steuererklaerung/index.html', path: overview.path, title: overview.title, description: overview.description, html: still(<Overview />), index: true, picture: 'steuererklaerung', changed: REVISED, data: structured.overview(overview.path, overview.name, overview.title, overview.description, all(TOPICS), overview.questions) },
  ...guides.map(
    (guide): SitePage => ({
      file: `${guidePath(guide.slug).slice(1)}index.html`,
      path: guidePath(guide.slug),
      title: plain(guide.title),
      description: plain(guide.description),
      html: still(<GuidePage guide={guide} />),
      script: guide.calculator && 'page',
      index: true,
      changed: guide.checked,
      picture: guide.slug,
      data: structured.guide(guide),
    }),
  ),
  ...info(operator).map((page): SitePage => ({ file: `${page.path.slice(1)}index.html`, path: page.path, title: plain(page.title), description: plain(page.description), html: still(<InfoPage page={page} />), index: true, changed: REVISED, picture: page.path.slice(1, -1), data: structured.info(page) })),
  ...legal(),
];

export const pages = (): SitePage[] => (operator.launched ? launched() : before());

/** Other files of the site by name. */
export const texts = (): Record<string, string> => (operator.launched ? { 'llms.txt': llms(info(operator)), 'llms-full.txt': llmsFull(info(operator)) } : {});
