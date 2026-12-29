import { Fragment } from 'react';
import type { Term } from './api';
import { useExplain } from './context';
import './explain.css';
import { piecesOf } from './match';
import { e } from './texts';

/** A text whose tax words open their explanation. */
export function Terms({ text, own }: { text: string; own?: string }) {
  const { terms, open } = useExplain();
  return piecesOf(text, terms, own).map((piece, i) =>
    typeof piece === 'string' ? (
      <Fragment key={i}>{piece}</Fragment>
    ) : (
      <button key={i} type="button" className="ex-word" aria-haspopup="dialog" onClick={() => open(piece.id)}>
        {piece.word}
      </button>
    ),
  );
}

/** The one quiet control: opens the explanation of a line or a question. */
export function ExplainButton({ term, named = false }: { term: Term | undefined; named?: boolean }) {
  const { open } = useExplain();
  if (!term) return null;
  return (
    <button type="button" className="ex-open" aria-haspopup="dialog" aria-label={e.openNamed(term.term)} onClick={() => open(term.id)}>
      {named ? e.openNamed(term.term) : e.open}
    </button>
  );
}
