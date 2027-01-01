/** The way on paper: fill in, sign and enclose, post. */
import { Disclaimer } from '../disclaimer/Disclaimer';
import { Link } from 'react-router';
import type { Assessment, OfficialForm } from '../types';
import { buttonClass } from '../ui';
import { Documents, filingLink, FormNames, KeepReady, Next, Official, PdfLink, Screen } from './parts';
import { ReviewNote } from './Review';
import { SentForm } from './SentForm';
import { f } from './texts';
import type { Filing } from './types';

const OFFICES = 'https://www.bzst.de/DE/Service/Behoerdenwegweiser/Finanzamtsuche/GemFa/finanzamtsuche_node.html';

export const PAPER_STEPS = ['ausfuellen', 'belege', 'post'] as const;
const at = (step: (typeof PAPER_STEPS)[number]) => {
  const progress = { at: PAPER_STEPS.indexOf(step) + 1, of: PAPER_STEPS.length };
  return { count: f.steps(progress.at, progress.of), progress };
};

export function FillIn({ id, filing, forms }: { id: number; filing: Filing; forms: OfficialForm[] }) {
  return (
    <Screen title={f.paper.formsTitle} {...at('ausfuellen')} thing="certificate">
      <PdfLink id={id} route="paper" />
      <ol className="filing-steps">
        <li>
          <p>{f.paper.formsPrint}</p>
          {filing.paper_forms && <Official href={filing.paper_forms}>{f.paper.formsLink(filing.year)}</Official>}
        </li>
        <li>{f.paper.formsCopy}</li>
      </ol>
      <FormNames title={f.paper.formsList} forms={forms} />
      <Next back={filingLink(id)}>
        <Link to={filingLink(id, 'belege')} className={buttonClass('primary')}>
          {f.next}
        </Link>
      </Next>
    </Screen>
  );
}

export function Enclose({ assessment, filing }: { assessment: Assessment; filing: Filing }) {
  const people = assessment.entities.filter((entity) => entity.kind === 'taxpayer').map((entity) => entity.label ?? '');
  const both = assessment.filing === 'joint' && people.length > 1;
  const send = filing.documents.filter((item) => item.action === 'send');
  return (
    <Screen title={f.paper.signTitle} {...at('belege')} thing="stamp">
      <p>{both ? f.paper.signBoth(people.join(' und ')) : f.paper.signOne}</p>
      {send.length === 0 ? (
        <section>
          <h2>{f.paper.documentsTitle}</h2>
          <p>{f.paper.documentsNone}</p>
        </section>
      ) : (
        <Documents title={f.paper.documentsTitle} text={f.paper.copies} items={send} />
      )}
      <KeepReady items={filing.documents} />
      <Next back={filingLink(assessment.id, 'ausfuellen')}>
        <Link to={filingLink(assessment.id, 'post')} className={buttonClass('primary')}>
          {f.next}
        </Link>
      </Next>
    </Screen>
  );
}

export function Post({ assessment, filing }: { assessment: Assessment; filing: Filing }) {
  const { id } = assessment;
  return (
    <Screen title={f.paper.postTitle} {...at('post')} thing="envelope">
      <ReviewNote assessment={assessment} filing={filing} onlyOpen />
      <ol className="filing-steps">
        <li>{f.paper.copy}</li>
        <li>
          <p>{f.paper.office}</p>
          <Official href={OFFICES}>{f.paper.officeLink}</Official>
        </li>
        <li>{f.paper.postage}</li>
      </ol>
      <Disclaimer />
      <SentForm id={id} route="paper" year={filing.year} />
      <Next back={filingLink(id, 'belege')}>{null}</Next>
    </Screen>
  );
}
