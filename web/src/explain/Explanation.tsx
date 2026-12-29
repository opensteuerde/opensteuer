import type { Ref } from 'react';
import type { Figures, Term } from './api';
import './explain.css';
import { Figure } from './Figure';
import { Terms } from './Terms';
import { e } from './texts';

/** One entry: what it is, an example with numbers, what it means for you. */
export function Explanation({ term, figures, titleId, heading, page = false }: { term: Term; figures: Figures; titleId: string; heading?: Ref<HTMLHeadingElement>; /** The entry is the whole page. */ page?: boolean }) {
  const Title = page ? 'h1' : 'h2';
  const Part = page ? 'h2' : 'h3';
  return (
    <div className="ex">
      <header>
        <Title className="ex-title" id={titleId} ref={heading} tabIndex={-1}>
          {term.term}
        </Title>
        <p className="ex-plain">{term.plain}</p>
      </header>
      <section aria-label={e.what}>
        <p>
          <Terms text={term.what} own={term.id} />
        </p>
      </section>
      <section className="ex-example">
        <Part>{e.example}</Part>
        {/* The picture tells the same example, only with amounts one can move. */}
        {term.figure ? (
          <Figure name={term.figure} figures={figures} />
        ) : (
          <p>
            <Terms text={term.example} own={term.id} />
          </p>
        )}
      </section>
      <section>
        <Part>{e.you}</Part>
        <p>
          <Terms text={term.you} own={term.id} />
        </p>
      </section>
      <p className="ex-law">
        {e.law} {term.law}
      </p>
    </div>
  );
}
