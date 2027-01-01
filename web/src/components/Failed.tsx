/** What stands there when a page cannot show its data: what happened, a second try, and a way out. */
import { useQueryClient } from '@tanstack/react-query';
import { Link } from 'react-router';
import { useEdition } from '../edition';
import { t } from '../texts';
import { Button, buttonClass, Icon, Thing } from '../ui';

/** `missing`: the address leads to something that does not exist (any more), so asking again is no use. */
export function Failed({ missing = false }: { missing?: boolean }) {
  const client = useQueryClient();
  const edition = useEdition();
  // Starts again from nothing, so that the page shows at once that it is loading.
  const again = () => void client.resetQueries({ predicate: ({ state }) => state.status === 'error' });
  return (
    <div className="page failed" role="alert">
      <Thing name={missing ? 'box' : 'bulb'} />
      <h1 className="question">{missing ? t.failed.missing : t.failed.title}</h1>
      <p>{missing ? t.failed.missingText : edition ? t.failed.text : t.failed.serverText}</p>
      <div className="failed-ways">
        {!missing && (
          <Button variant="primary" onClick={again}>
            <Icon name="refresh" />
            {t.failed.again}
          </Button>
        )}
        <Link to="/uebersicht" className={buttonClass(missing ? 'primary' : 'secondary')}>
          {t.summary.toOverview}
        </Link>
      </div>
    </div>
  );
}
