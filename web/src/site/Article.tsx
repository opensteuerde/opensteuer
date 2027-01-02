/** One page of the site: the answer first, then example, calculator, sections and sources. */
import { Asked } from '../landing/Asked';
import { Icon, Person, Thing, type PersonName } from '../ui';
import { Calculator } from './Calculator';
import { rulesIn } from './figures';
import type { Block, Guide, Page } from './guide-types';
import { guideOf, guidePath, isTopic } from './guides';
import { GUIDES, SECURITY } from './info';
import { Path, Site, Start } from './Layout';
import { breakable, Rich } from './text';
import { Vault } from '../landing/Vault';
import { overview } from './ways';

const id = (title: string) => title.toLowerCase().replace(/[äöüß]/g, (c) => ({ ä: 'ae', ö: 'oe', ü: 'ue', ß: 'ss' })[c] as string).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');

export function Section({ block }: { block: Block }) {
  const name = id(block.title);
  return (
    <section aria-labelledby={name} className={block.card && 'st-card'} data-tab={block.card?.[1]}>
      {block.card && <Thing name={block.card[0]} />}
      <h2 id={name}>
        <Rich>{block.title}</Rich>
      </h2>
      {block.text?.map((text) => (
        <p key={text}>
          <Rich>{text}</Rich>
        </p>
      ))}
      {block.list && (
        <ul>
          {block.list.map((item) => (
            <li key={item}>
              <Rich>{item}</Rich>
            </li>
          ))}
        </ul>
      )}
      {block.steps && (
        <ol>
          {block.steps.map(([title, text]) => (
            <li key={title}>
              <strong>{title}</strong>
              <span>
                <Rich>{text}</Rich>
              </span>
            </li>
          ))}
        </ol>
      )}
      {block.table && (
        <div className="st-table" role="group" aria-labelledby={name} tabIndex={0}>
          <table>
            <thead>
              <tr>
                {block.table.head.map((cell) =>
                  cell ? (
                    <th key={cell} scope="col">
                      <Rich>{cell}</Rich>
                    </th>
                  ) : (
                    <td key="empty" />
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {block.table.rows.map(([first = '', ...cells]) => (
                <tr key={first + cells.join()}>
                  <th scope="row">
                    <Rich>{first}</Rich>
                  </th>
                  {cells.map((cell, i) => (
                    <td key={i}>
                      <Rich>{cell}</Rich>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {block.code && (
        <dl className="st-code">
          {block.code.map(([title, command]) => (
            <div key={title}>
              <dt>{title}</dt>
              <dd>
                <code>{command}</code>
              </dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}

/** Over the whole width below the text. */
export function Questions({ of, who }: { of: NonNullable<Page['questions']>; who?: PersonName }) {
  return (
    <section className="lp-wrap st-asked" aria-labelledby="fragen">
      <h2 id="fragen">Häufige Fragen</h2>
      <Asked questions={of} who={who}>
        {(answer) => <Rich>{answer}</Rich>}
      </Asked>
    </section>
  );
}

const Art = ({ of: { person, thing } }: { of: Pick<Page, 'person' | 'thing'> }) => (person ? <Person name={person} /> : <Thing name={thing} />);

export function Head({ page, path }: { page: Omit<Page, 'path'>; path: Array<[string, string]> }) {
  return (
    <div className="st-head" data-tab={page.tab}>
      <div className="lp-wrap">
        <Path of={path} />
        <div className="st-title">
          <h1>{breakable(page.heading)}</h1>
          <Art of={page} />
        </div>
      </div>
    </div>
  );
}

/** Everything a page names, for the list of sources: the sources of the guide and those of its figures. */
const sourcesOf = (guide: Guide) => {
  const named = new Map(guide.sources.map(([name, address]) => [address, name]));
  const texts = JSON.stringify([guide.answer, guide.blocks, guide.example ?? '', guide.questions ?? '']);
  for (const rule of rulesIn(texts)) if (rule.source.startsWith('https://www.gesetze-im-internet.de/') && !named.has(rule.source)) named.set(rule.source, rule.citation);
  return [...named].map(([address, name]) => [name, address] as const);
};

const day = (iso: string) => new Date(`${iso}T12:00:00Z`).toLocaleDateString('de-DE', { day: 'numeric', month: 'long', year: 'numeric', timeZone: 'UTC' });

export function GuidePage({ guide }: { guide: Guide }) {
  const { example } = guide;
  return (
    <Site here={guidePath(guide.slug)}>
      <Head page={guide} path={[['/', 'Start'], isTopic(guide.slug) ? [overview.path, overview.name] : [GUIDES, 'Ratgeber'], [guidePath(guide.slug), guide.name]]} />
      <div className="lp-wrap st-body" data-tab={guide.tab} data-wide={!example && !guide.calculator ? '' : undefined}>
        <p className="st-answer">
          <Rich>{guide.answer}</Rich>
        </p>
        {(example || guide.calculator) && (
          <div className="st-aside">
            {example && (
              <section className="st-slip" aria-labelledby="beispiel">
                <h2 id="beispiel">
                  <small>Beispiel</small> <Rich>{example.title}</Rich>
                </h2>
                <dl>
                  {example.rows.map(([name, value]) => (
                    <div key={name}>
                      <dt>
                        <Rich>{name}</Rich>
                      </dt>
                      <dd>
                        <Rich>{value}</Rich>
                      </dd>
                    </div>
                  ))}
                  <div className="st-sum">
                    <dt>
                      <Rich>{example.result[0]}</Rich>
                    </dt>
                    <dd>
                      <Rich>{example.result[1]}</Rich>
                    </dd>
                  </div>
                </dl>
                <p>
                  <Rich>{example.text}</Rich>
                </p>
              </section>
            )}
            {guide.calculator && <Calculator name={guide.calculator} />}
          </div>
        )}
        <article className="st-text">
          {guide.blocks.map((block) => (
            <Section key={block.title} block={block} />
          ))}
          <section aria-labelledby="quellen" className="st-sources">
            <h2 id="quellen">Quellen</h2>
            <ul className="st-links">
              {sourcesOf(guide).map(([name, address]) => (
                <li key={address}>
                  <a href={address}>
                    {name}
                    <Icon name="next" size={20} />
                  </a>
                </li>
              ))}
            </ul>
            <p>
              Zuletzt geprüft am <time dateTime={guide.checked}>{day(guide.checked)}</time>. Die Beispiele sind erfunden und mit opensteuer gerechnet. Diese Seite erklärt die Regeln allgemein und ersetzt keine Steuerberatung.
            </p>
          </section>
        </article>
      </div>
      {guide.questions && <Questions of={guide.questions} who={guide.person} />}
      <Related slugs={guide.related} />
      <Start title="Und was kommt bei dir heraus?" text="opensteuer fragt dich Schritt für Schritt und rechnet mit. Kostenlos und ohne Konto." />
    </Site>
  );
}

export const Tile = ({ slug }: { slug: string }) => {
  const guide = guideOf(slug);
  return (
    <a href={guidePath(slug)} className="st-tile" data-tab={guide.tab} data-person={guide.person && ''}>
      <Art of={guide} />
      <span>{breakable(guide.name)}</span>
    </a>
  );
};

function Related({ slugs }: { slugs: string[] }) {
  return (
    <section className="lp-wrap st-related" aria-labelledby="weiter">
      <h2 id="weiter">Passt auch dazu</h2>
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

export function InfoPage({ page }: { page: Page }) {
  return (
    <Site here={page.path}>
      <Head page={page} path={[['/', 'Start'], [page.path, page.name]]} />
      <div className="lp-wrap st-body" data-tab={page.tab} data-wide="">
        <p className="st-answer">
          <Rich>{page.answer}</Rich>
        </p>
        {page.path === SECURITY && <Vault />}
        <article className={page.blocks.some((block) => block.card) ? 'st-text st-cards' : 'st-text'}>
          {page.blocks.map((block) => (
            <Section key={block.title} block={block} />
          ))}
        </article>
      </div>
      {page.questions && <Questions of={page.questions} />}
      <Start title="Probier es aus" text="Kostenlos und ohne Konto. Du kannst jederzeit aufhören und später weitermachen." />
    </Site>
  );
}
