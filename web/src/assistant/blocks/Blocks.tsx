import './blocks.css';
import { Breakdown, Compare, Deadline, Result } from './Figures';
import { Questions } from './Questions';
import { Settled } from './Settled';
import { b } from './texts';
import { Topics } from './Topics';
import { TryOut } from './TryOut';
import type { Block } from './types';

interface Props {
  /** Only kinds that `canShow` knows. */
  blocks: Block[];
  caseId: number | null;
  onLeave: () => void;
  /** Asks the next question; missing where one cannot be asked now. */
  onAsk?: (question: string) => void;
}

/** What an answer shows besides its words. Every figure comes from the server. */
export function Blocks({ blocks, caseId, onLeave, onAsk }: Props) {
  return blocks.map((block) => {
    if (block.kind === 'topics') return <Topics key={block.kind} block={block} />;
    if (block.kind === 'deadline') return <Deadline key={block.kind} block={block} />;
    if (block.kind === 'followups') {
      return (
        onAsk && (
          <ul key={block.kind} className="assistant-chips block-next" aria-label={b.followups}>
            {block.questions.map((question) => (
              <li key={question}>
                <button type="button" onClick={() => onAsk(question)}>
                  {question}
                </button>
              </li>
            ))}
          </ul>
        )
      );
    }
    if (caseId === null) return null;
    if (block.kind === 'questions') return <Questions key={block.kind} block={block} caseId={caseId} onLeave={onLeave} />;
    if (block.kind === 'breakdown' && !block.balance) return <Breakdown key={block.kind} block={block} />;
    return (
      <Settled key={block.kind} caseId={caseId} onLeave={onLeave}>
        {block.kind === 'result' && <Result block={block} caseId={caseId} onLeave={onLeave} />}
        {block.kind === 'breakdown' && <Breakdown block={block} />}
        {block.kind === 'compare' && <Compare block={block} caseId={caseId} />}
        {block.kind === 'try' && <TryOut block={block} caseId={caseId} />}
      </Settled>
    );
  });
}
