/** "Fertig, und jetzt?": the way from the result to the tax office. Every screen has its own address. */
import { Disclaimer } from '../disclaimer/Disclaimer';
import { Link, Navigate, useParams, useSearchParams } from 'react-router';
import { formatDate } from '../dashboard/model';
import { useAssessment, useForms } from '../hooks';
import type { Assessment, OfficialFormsView } from '../types';
import { buttonClass, Icon, Money, Thing } from '../ui';
import { signOf } from '../money';
import { useFiling } from './api';
import { Compare, NoticeForm } from './Notice';
import { Account, CheckAndSend, ONLINE_STEPS, OpenForm, Values } from './Online';
import { Enclose, FillIn, PAPER_STEPS, Post } from './Paper';
import { filingLink, Next, PdfLink, Screen } from './parts';
import { Sent } from './Sent';
import { f } from './texts';
import type { Filing } from './types';

export function FilingPage() {
  const id = Number(useParams().id);
  const step = useSearchParams()[0].get('schritt') ?? '';
  const assessment = useAssessment(id);
  const filing = useFiling(id);
  const forms = useForms(id);
  if (assessment.isError || filing.isError || forms.isError) return <p className="page" role="alert">{f.loadFailed}</p>;
  if (!assessment.data || !filing.data || !forms.data) return <p className="page muted">{f.loading}</p>;
  return <Step id={id} step={step} assessment={assessment.data} filing={filing.data} forms={forms.data} />;
}

function Step({ id, step, assessment, filing, forms }: { id: number; step: string; assessment: Assessment; filing: Filing; forms: OfficialFormsView }) {
  const sent = filing.submission;
  if (sent) {
    if (step === 'bescheid') return <NoticeForm id={id} sent={sent} />;
    if (step === 'vergleich' && sent.notice) return <Compare id={id} sent={sent} notice={sent.notice} assessment={assessment} />;
    // After changes the same way can be taken once more.
    if (!sent.reopened || step === '' || step === 'vergleich') return <Sent id={id} sent={sent} filing={filing} assessment={assessment} />;
  }
  if (!filing.forms_available) return <TooEarly id={id} year={filing.year} />;
  if (filing.balance === null) return <NotReady id={id} />;
  const online = (ONLINE_STEPS as readonly string[]).includes(step);
  const paper = (PAPER_STEPS as readonly string[]).includes(step);
  if (paper && filing.must_online) return <Navigate to={filingLink(id)} replace />;
  if (step === 'konto') return <Account assessment={assessment} />;
  if (step === 'formular') return <OpenForm id={id} filing={filing} forms={forms.forms} />;
  if (step === 'werte') return <Values assessment={assessment} forms={forms.forms} />;
  if (step === 'senden') return <CheckAndSend id={id} filing={filing} />;
  if (step === 'ausfuellen') return <FillIn id={id} filing={filing} forms={forms.forms} />;
  if (step === 'belege') return <Enclose assessment={assessment} filing={filing} />;
  if (step === 'post') return <Post id={id} filing={filing} />;
  if (step !== '' && step !== 'weg' && !online && !paper) return <Navigate to={filingLink(id)} replace />;
  return <Choice id={id} filing={filing} balance={filing.balance} />;
}

function Choice({ id, filing, balance }: { id: number; filing: Filing; balance: string }) {
  const sign = signOf(balance);
  const must = filing.must_online === true;
  return (
    <Screen title={must ? f.choice.titleOnline : f.choice.title}>
      <p className="filing-result">
        <span>{sign < 0 ? f.refund : sign > 0 ? f.payment : f.even}</span>
        {sign !== 0 && <Money amount={balance} kind="balance" className="marked" />}
      </p>
      {filing.filing_kind === 'mandatory' && filing.deadline && <p className="filing-until">{f.choice.until(formatDate(filing.deadline.mandatory))}</p>}
      {must && (
        <div>
          <p>{f.choice.must}</p>
          <details className="filing-more">
            <summary>{f.choice.mustWhy}</summary>
            <p>{f.choice.mustNote}</p>
          </details>
        </div>
      )}
      <div className="filing-ways">
        <Link to={filingLink(id, 'konto')} className="card filing-way filing-way--first">
          <Thing name="laptop" />
          <span>
            {!must && <span className="filing-badge">{f.choice.onlineBadge}</span>}
            <strong>{f.choice.online}</strong>
            <span>{f.choice.onlineText}</span>
          </span>
          <Icon name="next" size={20} />
        </Link>
        {!must && (
          <Link to={filingLink(id, 'ausfuellen')} className="card filing-way">
            <Thing name="envelope" />
            <span>
              <strong>{f.choice.paper}</strong>
              <span>{f.choice.paperText}</span>
            </span>
            <Icon name="next" size={20} />
          </Link>
        )}
      </div>
      {filing.open_lines > 0 && (
        <p>
          <Link to={`/fall/${id}/formular`}>{f.choice.openLines(filing.open_lines)}</Link>
        </p>
      )}
      <PdfLink id={id} route={must ? 'online' : 'paper'} />
      <p className="muted">{f.choice.direct}</p>
      <Disclaimer />
      {filing.submission && <Next back={`/fall/${id}/abgeben`}>{null}</Next>}
    </Screen>
  );
}

function NotReady({ id }: { id: number }) {
  return (
    <Screen title={f.open.title}>
      <p>{f.open.text}</p>
      <Next back="/uebersicht">
        <Link to={`/fall/${id}/los`} className={buttonClass('primary')}>
          {f.open.link}
        </Link>
      </Next>
    </Screen>
  );
}

function TooEarly({ id, year }: { id: number; year: number }) {
  return (
    <Screen title={f.later.title(year)} thing="calendar">
      <p>{f.later.text(year)}</p>
      <Next back="/uebersicht">
        <Link to={`/fall/${id}/formular`} className={buttonClass('secondary')}>
          {f.later.values}
        </Link>
      </Next>
    </Screen>
  );
}

