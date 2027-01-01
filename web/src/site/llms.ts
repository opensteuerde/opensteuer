/** llms.txt and llms-full.txt: the site for language models that answer questions about taxes. */
import type { Page } from './guide-types';
import { guideOf, guidePath, guides, SHELVES, TOPICS } from './guides';
import { operator } from './operator';
import { markdown, plain } from './text';
import { overview } from './ways';

const { url } = operator;
const INTRO = `# opensteuer

> Kostenloses Programm für die deutsche Steuererklärung (Einkommensteuer, Jahre 2023 bis 2026). Es stellt einfache Fragen, rechnet die Steuer aus und zeigt für jede Zeile in Mein ELSTER den passenden Wert. Die Angaben bleiben auf dem Gerät, ein Konto gibt es nicht.

Das Programm läuft im Browser: ${operator.app}
${operator.source ? `Quellcode (AGPL): ${operator.source}\n` : ''}
Es schickt nichts ans Finanzamt und ersetzt keine Steuerberatung. Die Beträge im Ratgeber kommen aus den Steuergesetzen für 2025 und 2026, die Beispiele hat das Programm gerechnet.`;

const line = (name: string, path: string, text: string) => `- [${name}](${url}${path}): ${plain(text)}`;

export const llms = (pages: Page[]) =>
  [INTRO, '## Das Programm', pages.map((page) => line(page.name, page.path, page.description)).join('\n'), '## Steuererklärung machen', line(overview.name, overview.path, overview.description), ...[...TOPICS, ...SHELVES].flatMap(([name, , slugs]) => [`## ${TOPICS.some(([topic]) => topic === name) ? 'Steuererklärung' : 'Ratgeber'}: ${name}`, slugs.map((slug) => line(guideOf(slug).name, guidePath(slug), guideOf(slug).description)).join('\n')]), '## Alles in einer Datei', `- [llms-full.txt](${url}/llms-full.txt): alle Seiten als Markdown`].join('\n\n') + '\n';

export const llmsFull = (pages: Page[]) => [INTRO, ...[...pages, overview].map((page) => markdown(page, url)), ...guides.map((guide) => markdown({ ...guide, path: guidePath(guide.slug) }, url))].join('\n\n---\n\n') + '\n';
