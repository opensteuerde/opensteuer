import { useState } from 'react';
import { api } from '../api';
import { t } from '../texts';
import { Button, Icon } from '../ui';
import { download } from './SaveFile';

/** Saves the case as a JSON file; the text is passed on as received, no number is parsed. */
export function ExportButton({ id }: { id: number }) {
  const [failed, setFailed] = useState(false);
  async function save() {
    setFailed(false);
    try {
      await download(new Blob([await api.exportText(id)], { type: 'application/json' }), `opensteuer-fall-${id}.json`);
    } catch {
      setFailed(true);
    }
  }
  return (
    <div className="export">
      <Button onClick={() => void save()}>
        <Icon name="download" />
        {t.exchange.export}
      </Button>
      {failed && (
        <p className="err" role="alert">
          {t.exchange.exportFailed}
        </p>
      )}
    </div>
  );
}
