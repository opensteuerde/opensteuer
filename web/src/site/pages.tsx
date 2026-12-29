/** The pages of the public site: written as HTML at build time, only the start page also runs in the browser. */
import type { ReactNode } from 'react';
import { StaticRouter } from 'react-router';
import { renderToString } from 'react-dom/server';
import { LandingPage } from '../landing/LandingPage';
import { Imprint, Missing, Privacy } from './legal';
import { operator } from './operator';

const page = (node: ReactNode, location: string) => renderToString(<StaticRouter location={location}>{node}</StaticRouter>);

export const url = operator.url;
export const pages = () => [
  { file: 'index.html', path: '/', title: 'opensteuer: Steuererklärung kostenlos selbst machen', description: 'opensteuer fragt dich in normalem Deutsch nach deinem Jahr und rechnet mit, wie viel du ungefähr zurückbekommst. Das Programm ist kostenlos und kommt bald.', html: page(<LandingPage soon />, '/'), script: true, index: true },
  { file: 'impressum/index.html', path: '/impressum/', title: 'Impressum | opensteuer', description: 'Wer opensteuer betreibt und wie du uns erreichst.', html: page(<Imprint />, '/impressum/'), script: false, index: true },
  { file: 'datenschutz/index.html', path: '/datenschutz/', title: 'Datenschutz | opensteuer', description: 'Welche Daten beim Besuch dieser Website anfallen.', html: page(<Privacy />, '/datenschutz/'), script: false, index: true },
  { file: '404.html', path: '/404.html', title: 'Seite nicht gefunden | opensteuer', description: 'Diese Seite gibt es nicht.', html: page(<Missing />, '/404.html'), script: false, index: false },
];
