/** The two pages above the others: all guides on shelves like the register of the program, and how filing works for whom. */
import { SHELVES, TOPICS } from './guides';
import { GUIDES } from './info';
import { Path, Site, Start } from './Layout';
import { Head, Questions, Section, Tile } from './Article';
import { Rich } from './text';
import { overview } from './ways';

export const hub = {
  title: 'Steuer-Ratgeber für 2025 und 2026: einfach erklärt',
  description: 'Was du absetzen kannst, bis wann du abgeben musst und wo du es bei Mein ELSTER einträgst. Mit gerechneten Beispielen und Quellen.',
  heading: 'Was willst du wissen?',
  lead: 'Kurze Antworten zur Steuererklärung für 2025 und 2026. Jede Seite nennt ihre Quellen, und die Beispiele hat opensteuer gerechnet.',
};

function Shelf({ of: [name, tab, slugs] }: { of: (typeof SHELVES)[number] }) {
  return (
    <section id={tab} className="st-shelf" data-tab={tab} aria-labelledby={`${tab}-titel`}>
      <h2 id={`${tab}-titel`}>{name}</h2>
      <ul>
        {slugs.map((slug) => (
          <li key={slug}>
            <Tile slug={slug} />
          </li>
        ))}
      </ul>
    </section>
  );
}

export function Overview() {
  return (
    <Site here={overview.path}>
      <Head page={overview} path={[['/', 'Start'], [overview.path, overview.name]]} />
      <div className="lp-wrap st-body" data-tab={overview.tab} data-wide="">
        <p className="st-answer">
          <Rich>{overview.answer}</Rich>
        </p>
        {TOPICS.map((shelf) => (
          <Shelf key={shelf[1]} of={shelf} />
        ))}
        <article className="st-text">
          {overview.blocks.map((block) => (
            <Section key={block.title} block={block} />
          ))}
          <Questions of={overview.questions ?? []} />
        </article>
      </div>
      <Start title="Fang einfach an" text="Kostenlos und ohne Konto. Du siehst vor dem Abgeben, was herauskommt." />
    </Site>
  );
}

export function Hub() {
  return (
    <Site here={GUIDES}>
      <div className="st-head st-head--hub">
        <div className="lp-wrap">
          <Path of={[['/', 'Start'], [GUIDES, 'Ratgeber']]} />
          <h1>{hub.heading}</h1>
          <p>{hub.lead}</p>
        </div>
        <nav className="lp-wrap st-tabs" aria-label="Themen">
          {SHELVES.map(([name, tab]) => (
            <a key={tab} href={`#${tab}`} data-tab={tab}>
              {name}
            </a>
          ))}
        </nav>
      </div>
      <div className="lp-wrap st-shelves">
        {SHELVES.map((shelf) => (
          <Shelf key={shelf[1]} of={shelf} />
        ))}
      </div>
      <Start title="Lieber gleich ausfüllen?" text="opensteuer fragt dich, was bei dir vorkam, und rechnet mit. Kostenlos und ohne Konto." />
    </Site>
  );
}
