/** The only place that brings up the backup without being asked: one line, gone as soon as there is a current one. */
import { Link } from 'react-router';
import { DEVICE_PATH } from '../edition';
import { buttonClass, Icon } from '../ui';
import { useDevice } from './client';
import { b } from './texts';

export const dayOf = (iso: string) => new Date(iso).toLocaleDateString('de-DE', { day: '2-digit', month: '2-digit', year: 'numeric' });

export function Reminder() {
  const { revision, backup } = useDevice();
  if (revision === null || backup?.revision === revision) return null;
  return (
    <aside className="backup-line" aria-label={b.reminder.label}>
      <Icon name="device" size={20} />
      <p>{backup ? b.reminder.since(dayOf(backup.at)) : b.reminder.never}</p>
      <Link to={DEVICE_PATH} className={buttonClass('secondary')}>
        {b.reminder.action}
      </Link>
    </aside>
  );
}
