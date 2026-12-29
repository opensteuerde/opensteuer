/** Below the button for a certificate: which photos work, what has to be loaded for them once, and how far it is. */
import { usePictures } from './pictures';
import { b } from './texts';

const megabytes = (bytes: number) => Math.max(1, Math.round(bytes / 1e6));

export function PictureStatus() {
  const { missing, busy } = usePictures();
  if (!busy) return <p className="upload-note">{missing ? `${b.pictures.tip} ${b.pictures.once(megabytes(missing))}` : b.pictures.tip}</p>;
  const percent = Math.round(busy.part * 100);
  const text = busy.step === 'load' && missing ? b.pictures.loading(megabytes(missing)) : b.pictures.reading;
  return (
    <div className="upload-note picture-status">
      <p>{text}</p>
      <div className="boot-bar" role="progressbar" aria-label={text} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}>
        <span style={{ width: `${percent}%` }} />
      </div>
    </div>
  );
}
