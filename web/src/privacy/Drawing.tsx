// The drawings about privacy, in the shapes and colours of ui/Thing.tsx.

import type { EditionName } from './texts';

/** The device with the filled-in sheet inside it, and the copy a person keeps beside it. */
export function Kept({ edition }: { edition: EditionName }) {
  const upright = edition === 'app';
  return (
    <span className="thing pv-kept" aria-hidden="true">
      <svg viewBox="0 0 160 120" focusable="false">
        {upright ? (
          <>
            <rect className="k" x="26" y="6" width="68" height="106" rx="11" />
            <path className="w" d="M33 17h54v84H33z" />
          </>
        ) : (
          <>
            <rect className="k" x="10" y="14" width="100" height="74" rx="8" />
            <path className="w" d="M17 21h86v60H17z" />
            <path className="l" d="M2 92h116l7 12H-5z" />
            <path className="d" d="M46 92h28v5H46zM-5 104h130v4H-5z" />
          </>
        )}
        <g transform={upright ? 'translate(39 25)' : 'translate(25 28)'}>
          <path className="m" d="M0 0h22v6H0z" />
          <path className="l" d="M0 12h38v5H0zM0 22h30v5H0z" />
          <path className="y" d="M0 33h40v11H0z" />
          <path className="k" d="M20 37h15v3H20z" />
        </g>
        <g className="pv-copy" transform="translate(118 42) rotate(6)">
          <path className="d" d="M4 4h32v44H4z" />
          <path className="w" d="M0 0h24l8 8v36H0z" />
          <path className="m" d="M24 0l8 8h-8z" />
          <path className="l" d="M6 14h18v4H6zM6 22h14v4H6z" />
          <path className="y" d="M6 30h20v7H6z" />
        </g>
      </svg>
    </span>
  );
}

/** A line that is interrupted until somebody closes it. */
export function OpenSwitch() {
  return (
    <svg className="pv-switch" viewBox="0 0 64 32" aria-hidden="true" focusable="false" fill="none" strokeWidth="3" strokeLinecap="round">
      <path d="M2 24h14M48 24h14" />
      <path className="pv-lever" d="M18 23 42 8" />
      <circle cx="18" cy="24" r="4" />
      <circle cx="46" cy="24" r="4" />
    </svg>
  );
}
