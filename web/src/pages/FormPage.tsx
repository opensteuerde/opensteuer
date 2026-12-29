import { Disclaimer } from '../disclaimer/Disclaimer';
import { Link, useParams } from 'react-router';
import { ExportButton } from '../components/ExportButton';
import { filingLink } from '../filing/parts';
import { f } from '../filing/texts';
import { AnswersByAnnex } from '../forms/AnswersByAnnex';
import { OfficialForms } from '../forms/OfficialForms';
import { useAssessment, useCatalogue, useFacts, useForms } from '../hooks';
import { t } from '../texts';
import { buttonClass } from '../ui';

export function FormPage() {
  const id = Number(useParams().id);
  const assessment = useAssessment(id);
  const catalogue = useCatalogue(assessment.data?.year);
  const facts = useFacts(id);
  const forms = useForms(id);
  if (forms.isError) return <p className="page" role="alert">{t.form.failed}</p>;
  if (!assessment.data || !catalogue.data || !facts.data || !forms.data) return <p className="page muted">{t.loading}</p>;
  return (
    <div className="page form-page">
      <header className="page-head">
        <div>
          <h1 className="question">{t.form.title}</h1>
          <p>{forms.data.available ? t.form.introLines(assessment.data.year) : t.form.intro}</p>
          <p>{t.form.notSent}</p>
          {!forms.data.available && <p className="meta">{t.form.noForms(assessment.data.year)}</p>}
        </div>
        <div className="form-page-actions">
          {forms.data.available && (
            <Link to={filingLink(id)} className={buttonClass('primary')}>
              {f.link}
            </Link>
          )}
          <ExportButton id={id} />
        </div>
      </header>
      <Disclaimer />
      {forms.data.available ? (
        <OfficialForms assessment={assessment.data} data={forms.data} />
      ) : (
        <AnswersByAnnex assessment={assessment.data} catalogue={catalogue.data} facts={facts.data} />
      )}
    </div>
  );
}
