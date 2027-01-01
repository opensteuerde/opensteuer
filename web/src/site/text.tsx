/** Texts of the pages: `{figures}` and `[links](/address/)`, as elements, as plain text and as Markdown. */
import { Fragment, type ReactNode } from 'react';
import { fill } from './figures';
import type { Page, Guide } from './guide-types';

const LINK = /\[([^\]]+)\]\(([^)]+)\)/g;

/** Without links, for titles and structured data. */
export const plain = (text: string) => fill(text).replace(LINK, '$1');

export function Rich({ children }: { children: string }): ReactNode {
  const text = fill(children);
  const parts: ReactNode[] = [];
  let at = 0;
  for (const match of text.matchAll(LINK)) {
    parts.push(text.slice(at, match.index), <a href={match[2]}>{match[1]}</a>);
    at = match.index + match[0].length;
  }
  parts.push(text.slice(at));
  return parts.map((part, i) => <Fragment key={i}>{part}</Fragment>);
}

/** The longest words may break on a narrow tile or phone. */
export const breakable = (name: string) => name.replace('Lohnsteuer', 'Lohnsteuer\u00ad').replace('Nebenkosten', 'Nebenkosten\u00ad').replace('Kinderbe', 'Kinder\u00adbe').replace('Haushaltsh', 'Haushalts\u00adh').replace('Pendlerp', 'Pendler\u00adp').replace('Krankheitsk', 'Krankheits\u00adk').replace('Steuererk', 'Steuer\u00aderk').replace('Alleinerz', 'Allein\u00aderz').replace('Selbstst', 'Selbst\u00adst');

const day = (iso: string) => iso.split('-').reverse().join('.');

/** The whole page as Markdown, for llms-full.txt. */
export function markdown(page: Page & Partial<Guide>, url: string): string {
  const md = (text: string) => fill(text).replace(LINK, (_, word: string, address: string) => `[${word}](${address.startsWith('/') ? url : ''}${address})`);
  const row = (cells: string[]) => `| ${cells.map(md).join(' | ')} |`;
  const out = [`# ${md(page.heading)}`, `${url}${page.path}`, md(page.answer)];
  if (page.example) {
    const { title, rows, result, text } = page.example;
    out.push(`## Beispiel: ${md(title)}`, [...rows, result].map(([name, value]) => `- ${md(name)}: ${md(value)}`).join('\n'), md(text));
  }
  for (const block of page.blocks) {
    out.push(`## ${md(block.title)}`);
    if (block.text) out.push(...block.text.map(md));
    if (block.list) out.push(block.list.map((item) => `- ${md(item)}`).join('\n'));
    if (block.steps) out.push(block.steps.map(([name, text], i) => `${i + 1}. ${md(name)}: ${md(text)}`).join('\n'));
    if (block.table) out.push([row(block.table.head), row(block.table.head.map(() => '---')), ...block.table.rows.map(row)].join('\n'));
    if (block.code) out.push(...block.code.map(([name, command]) => `${md(name)}\n\n\`\`\`\n${command}\n\`\`\``));
  }
  for (const [question, answer] of page.questions ?? []) out.push(`### ${md(question)}`, md(answer));
  if (page.sources) out.push('## Quellen', page.sources.map(([name, address]) => `- [${name}](${address})`).join('\n'));
  if (page.checked) out.push(`Zuletzt geprüft am ${day(page.checked)}.`);
  return out.join('\n\n');
}
