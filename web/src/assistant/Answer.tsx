import { Link } from 'react-router';
import { Mascot } from '../components/Mascot';
import { buttonClass, Icon } from '../ui';
import type { Passage, Proposal, Source } from './api';
import { Accept } from './blocks/Accept';
import { Blocks } from './blocks/Blocks';
import { canShow } from './blocks/types';
import type { Exchange } from './conversation';
import { texts } from './texts';

const stepLink = (caseId: number, key: string) => `/fall/${caseId}/los?frage=${encodeURIComponent(key)}`;

interface Props {
  item: Exchange;
  caseId: number | null;
  busy: boolean;
  /** Called when a link leads to another page. */
  onLeave: () => void;
  /** Asks one of the next questions below the last answer. */
  onAsk?: (question: string) => void;
}

/** One question with its answer: the words, where they come from and what can be done next. */
export function Answer({ item, caseId, busy, onLeave, onAsk }: Props) {
  const [first, ...others] = item.passages;
  const blocks = item.blocks.filter((block) => canShow(block, caseId));
  // The blocks say the figures; without one of them the whole text is there.
  const text = blocks.length > 0 ? (item.short ?? item.text) : item.text;
  const asked = blocks.flatMap((block) => (block.kind === 'questions' ? block.keys : []));
  return (
    <div className="assistant-exchange">
      <p className="assistant-question">
        <span className="sr-only">{texts.you}: </span>
        {item.question}
      </p>
      <span className="assistant-face" aria-hidden="true">
        <Mascot size={22} />
      </span>
      <div className="assistant-answer" aria-live="polite" aria-busy={busy}>
        {item.notice && <p className="meta">{item.notice}</p>}
        {text && <Words text={text} />}
        {busy && !item.text && !first && (
          <p className="assistant-busy">
            <span className="assistant-dots" aria-hidden="true">
              <i />
              <i />
              <i />
            </span>
            {texts.busy}
          </p>
        )}
        {first && <PassageText passage={first} caseId={caseId} onLeave={onLeave} />}
        {others.length > 0 && (
          <div className="assistant-more">
            <p className="meta">{texts.more}</p>
            {others.map((passage) => (
              <details key={`${passage.kind}:${passage.id}`}>
                <summary>
                  {passage.title}
                  <Icon name="chevron" />
                </summary>
                <PassageText passage={passage} caseId={caseId} onLeave={onLeave} titled={false} />
              </details>
            ))}
          </div>
        )}
        {caseId !== null && item.proposals.map((proposal) => <Card key={proposal.key} proposal={proposal} caseId={caseId} />)}
        {blocks.length > 0 && (
          <div className="assistant-blocks">
            <Blocks blocks={blocks} caseId={caseId} onLeave={onLeave} onAsk={onAsk} />
          </div>
        )}
        {caseId !== null &&
          item.steps.filter((step) => !asked.includes(step.key)).map((step) => (
            <Link key={step.key} to={stepLink(caseId, step.key)} className={buttonClass('secondary', 'assistant-step')} onClick={onLeave}>
              <span>{step.label}</span>
              <Icon name="next" />
            </Link>
          ))}
        {item.sources.length > 0 && (
          <ul className="assistant-sources" aria-label={texts.sources}>
            {item.sources.map((source) => (
              <li key={`${source.kind}:${source.id}`}>
                <SourceLink source={source} caseId={caseId} onLeave={onLeave} />
              </li>
            ))}
          </ul>
        )}
        {!busy && <p className="assistant-origin">{item.stopped ? texts.stopped : item.origin === 'model' ? texts.fromModel(item.status) : texts.fromCatalogue}</p>}
      </div>
    </div>
  );
}

/** Paragraphs and lists; lines that start with a dash belong to a list. */
function Words({ text }: { text: string }) {
  const parts: { list: boolean; lines: string[] }[] = [];
  // An empty line only parts paragraphs; the gap between the blocks does that already.
  for (const line of text.split(/\n+(?=- )|\n/)) {
    const list = line.startsWith('- ');
    const last = parts[parts.length - 1];
    if (last?.list === list) last.lines.push(line);
    else parts.push({ list, lines: [line] });
  }
  return parts.map(({ list, lines }, number) =>
    list ? (
      <ul key={number} className="assistant-list">
        {lines.map((line, at) => (
          <li key={at}>{line.slice(2)}</li>
        ))}
      </ul>
    ) : (
      <p key={number} className="assistant-text">
        {lines.join('\n').trim()}
      </p>
    ),
  );
}

function PassageText({ passage, caseId, onLeave, titled = true }: { passage: Passage; caseId: number | null; onLeave: () => void; titled?: boolean }) {
  return (
    <div className="assistant-passage">
      {titled && <strong>{passage.title}</strong>}
      <p className="assistant-text">{passage.body}</p>
      <p className="assistant-sources">
        {passage.citation && <span>{passage.citation}</span>}
        {passage.url && (
          <a href={passage.url} target="_blank" rel="noreferrer">
            {texts.readSource}
          </a>
        )}
        {passage.key && caseId !== null && (
          <Link to={stepLink(caseId, passage.key)} onClick={onLeave}>
            {texts.toQuestion}
          </Link>
        )}
      </p>
    </div>
  );
}

function SourceLink({ source, caseId, onLeave }: { source: Source; caseId: number | null; onLeave: () => void }) {
  const words = source.checked ? source.title : `${source.title} (${texts.unchecked})`;
  if (source.key && caseId !== null) {
    return (
      <Link to={stepLink(caseId, source.key)} onClick={onLeave}>
        {words}
      </Link>
    );
  }
  if (source.kind === 'term') {
    return (
      <Link to={`/begriffe?wort=${source.id}`} onClick={onLeave}>
        {words}
      </Link>
    );
  }
  return (
    <>
      {source.url ? (
        <a href={source.url} target="_blank" rel="noreferrer">
          {words}
        </a>
      ) : (
        words
      )}
      {source.citation && `, ${source.citation.split(';')[0]}`}
    </>
  );
}

/** A proposed answer; only the click stores it. */
function Card({ proposal, caseId }: { proposal: Proposal; caseId: number }) {
  return (
    <div className="assistant-card">
      <p className="meta">{texts.proposal}</p>
      <p>{proposal.question}</p>
      <strong>{proposal.shown}</strong>
      <Accept caseId={caseId} facts={{ [proposal.key]: proposal.value }} />
    </div>
  );
}
