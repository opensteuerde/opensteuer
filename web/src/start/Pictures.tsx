/** The pictures of the first answers: a sheet of a calendar, and who files with whom. */
import type { ReactNode } from 'react';
import { Person } from './Card';

const Small = ({ children }: { children: ReactNode }) => (
  <span className="thing" aria-hidden="true">
    <svg viewBox="0 0 160 120" focusable="false">
      {children}
    </svg>
  </span>
);

export function YearLeaf({ year, done = false }: { year: number; done?: boolean }) {
  return (
    <Small>
      <path className="d" d="M30 24h108v88H30z" />
      <path className="w" d="M24 18h108v88H24z" />
      <path className="m" d="M24 18h108v20H24z" />
      <path className="k" d="M44 10h8v18h-8zM104 10h8v18h-8z" />
      <text className="k st-ink st-ink--leaf" x="78" y="84" textAnchor="middle">
        {year}
      </text>
      {done && (
        <g className="st-stamp">
          <rect className="y" x="88" y="74" width="40" height="40" rx="20" />
          <path className="sk" d="m98 94 8 8 14-16" strokeWidth="5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
      )}
    </Small>
  );
}

const sheet = (x: number, y: number, r: number) => (
  <g transform={`translate(${x} ${y}) rotate(${r})`}>
    <path className="w" d="M0 0h34v44H0z" />
    <path className="y" d="M6 24h22v9H6z" />
    <path className="m" d="M6 8h14v5H6z" />
  </g>
);

export function FilingPicture({ filing }: { filing: string }) {
  return (
    <Small>
      {filing === 'single' ? (
        <>
          <Person x={66} y={112} tone="d" />
          {sheet(100, 58, 8)}
        </>
      ) : filing === 'joint' ? (
        <>
          <Person x={112} y={112} s={0.95} tone="m" />
          <Person x={48} y={112} s={0.95} tone="d" />
          {sheet(63, 68, 0)}
        </>
      ) : (
        <>
          <Person x={122} y={112} s={0.72} tone="m" />
          <Person x={38} y={112} s={0.95} tone="d" />
          {sheet(64, 62, -6)}
          <g className="st-other">{sheet(128, 76, 8)}</g>
        </>
      )}
    </Small>
  );
}

export function ChildrenPicture({ n }: { n: number }) {
  return (
    <Small>
      {n === 0 ? (
        <path className="sl" d="M50 60h60" strokeWidth="9" strokeLinecap="round" />
      ) : (
        Array.from({ length: n }, (_, i) => <Person key={i} x={80 + (i - (n - 1) / 2) * (n > 3 ? 36 : 44)} y={106} s={n > 3 ? 0.5 : 0.66} tone={i % 2 ? 'm' : 'd'} />)
      )}
    </Small>
  );
}
