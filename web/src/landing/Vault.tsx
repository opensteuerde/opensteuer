/** Where the data lies: everything on the own device, nothing with us. The switch pulls the plug; it works without a script. */
import type { CSSProperties } from 'react';
import { Thing, type ThingName } from '../ui';
import { l } from './texts';

const PAPERS: Array<[ThingName, string]> = [
  ['certificate', 'family'],
  ['receipts', 'job'],
  ['healthcard', 'health'],
];

export function Vault() {
  const { here, net, off, on, us } = l.data;
  return (
    <div className="vault">
      <div className="vault-here">
        <p>
          <strong>{here[0]}</strong>
          <span>{here[1]}</span>
        </p>
        <div className="lp-device" aria-hidden="true">
          {PAPERS.map(([name, tab], i) => (
            <span key={name} data-tab={tab} style={{ '--i': i } as CSSProperties}>
              <Thing name={name} />
            </span>
          ))}
          <svg viewBox="0 0 520 330" focusable="false">
            <path className="lid" d="M84 20h352a18 18 0 0 1 18 18v222H66V38a18 18 0 0 1 18-18z" />
            <path className="screen" d="M88 42h344v196H88z" />
            <path className="base" d="M20 260h480l-14 30a18 18 0 0 1-16 10H50a18 18 0 0 1-16-10z" />
            <path className="notch" d="M214 260h92v8a8 8 0 0 1-8 8h-76a8 8 0 0 1-8-8z" />
            <g className="lock">
              <path className="shackle" d="M236 132v-22a24 24 0 0 1 48 0v22" />
              <rect x="222" y="128" width="76" height="60" rx="10" />
              <circle cx="260" cy="156" r="8" />
            </g>
          </svg>
        </div>
      </div>
      <svg className="vault-wire" viewBox="0 0 200 60" aria-hidden="true" focusable="false">
        <g className="plug">
          <path className="cord" d="M0 30h50" />
          <path className="body" d="M48 12h28a12 12 0 0 1 12 12v12a12 12 0 0 1-12 12H48z" />
          <path className="pins" d="M88 22h16M88 38h16" />
        </g>
        <g className="socket">
          <path className="cord" d="M150 30h50" />
          <path className="body" d="M152 10h-34a12 12 0 0 0-12 12v16a12 12 0 0 0 12 12h34z" />
        </g>
      </svg>
      <div className="vault-us">
        <p>
          <strong>{us[0]}</strong>
          <span>{us[1]}</span>
        </p>
        <svg viewBox="0 0 220 200" aria-hidden="true" focusable="false">
          <path className="case" d="M14 8h192v184H14zM14 69h192M14 131h192" />
          <path className="web" d="M206 8l-44 44M186 8q12 8 20 20M168 8q22 16 38 38M150 8q32 24 56 56" />
        </svg>
      </div>
      <label className="vault-switch">
        <input type="checkbox" role="switch" defaultChecked />
        <strong>{net}</strong>
        <span className="on">{on}</span>
        <span className="off">{off}</span>
      </label>
    </div>
  );
}
