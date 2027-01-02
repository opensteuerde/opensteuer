/** Frequent questions as people ask them: a face, the question in its bubble, the answer open below it. */
import type { ReactNode } from 'react';
import { Person, type PersonName } from '../ui';

/** Who asks, each on the register tab of the page about them. */
export const TAB_OF: Record<PersonName, string> = {
  pflegekraefte: 'health',
  'viel-unterwegs': 'about',
  'studium-ausbildung': 'provision',
  vermieter: 'home',
  familien: 'family',
  pendler: 'money',
  rente: 'provision',
  lehrkraefte: 'job',
  'nebenjob-selbststaendig': 'about',
  angestellte: 'job',
  'erster-job': 'home',
  'elterngeld-kurzarbeit': 'family',
  'krypto-aktien': 'money',
  hilfe: 'family',
};
const ALL: PersonName[] = (Object.keys(TAB_OF) as PersonName[]).filter((name) => name !== 'hilfe');

/** On a page about one group `who` asks everything; elsewhere everybody has one question. */
export function Asked({ questions, who, children }: { questions: string[][]; who?: PersonName; children?: (answer: string) => ReactNode }) {
  return (
    <ul className="asked">
      {questions.map(([question = '', answer = ''], i) => {
        const person = who ?? (ALL[i % ALL.length] as PersonName);
        return (
          <li key={question} data-tab={TAB_OF[person]}>
            <Person name={person} face />
            <h3>{question}</h3>
            <p>{children ? children(answer) : answer}</p>
          </li>
        );
      })}
    </ul>
  );
}
