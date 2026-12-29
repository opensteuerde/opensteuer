// Which explanation belongs to a line, a question or a word in a text.
import type { Term } from './api';

export const termOfNode = (terms: Term[], node: string): Term | undefined => terms.find((term) => term.nodes.includes(node));

/** The entry of the question itself, else of its screen, else of its topic. */
export function termOfQuestion(terms: Term[], question: { pattern: string | null; screen: string | null; topic: string | null }): Term | undefined {
  for (const name of [question.pattern, question.screen, question.topic]) {
    const found = name && terms.find((term) => term.asks.includes(name));
    if (found) return found;
  }
  return undefined;
}

export type Piece = string | { word: string; id: string };

const escaped = (word: string) => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');

/** Splits a text at the words that have an entry; each entry is marked once, where it comes first. */
export function piecesOf(text: string, terms: Term[], own?: string): Piece[] {
  const byWord = new Map(terms.flatMap((term) => term.words.map((word) => [word.toLowerCase(), term.id] as const)));
  if (byWord.size === 0) return [text];
  // The longest word wins: "Lohnsteuerbescheinigung" is not "Lohnsteuer".
  const words = [...byWord.keys()].sort((a, b) => b.length - a.length).map(escaped);
  const pieces: Piece[] = [];
  const seen = new Set(own ? [own] : []);
  let from = 0;
  for (const match of text.matchAll(new RegExp(`(?<![\\p{L}\\p{N}-])(?:${words.join('|')})(?![\\p{L}\\p{N}-])`, 'giu'))) {
    const id = byWord.get(match[0].toLowerCase());
    if (!id || seen.has(id)) continue;
    seen.add(id);
    if (match.index > from) pieces.push(text.slice(from, match.index));
    pieces.push({ word: match[0], id });
    from = match.index + match[0].length;
  }
  if (from < text.length) pieces.push(text.slice(from));
  return pieces;
}

const plain = (text: string) =>
  text
    .toLowerCase()
    .replace(/ß/g, 'ss')
    .normalize('NFD')
    .replace(/\p{M}/gu, '');

/** Entries for a search: the word itself first, then other names, then the text. */
export function searchTerms(terms: Term[], input: string): Term[] {
  const words = plain(input).split(/\s+/).filter(Boolean);
  if (words.length === 0) return terms;
  const rank = (term: Term): number => {
    const places = [term.term, `${term.plain} ${term.also} ${term.words.join(' ')}`, `${term.what} ${term.example} ${term.you}`].map(plain);
    let worst = 0;
    for (const word of words) {
      const at = places.findIndex((place) => place.includes(word));
      if (at < 0) return -1;
      worst = Math.max(worst, at);
    }
    return worst;
  };
  return terms
    .map((term) => ({ term, rank: rank(term) }))
    .filter((found) => found.rank >= 0)
    .sort((a, b) => a.rank - b.rank)
    .map((found) => found.term);
}
