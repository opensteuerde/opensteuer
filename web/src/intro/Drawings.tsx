// The pictures of the introduction, in the shapes and colours of ui/Thing.tsx. Parts with `in-part` come in one after the
// other (`--n`) when their screen is the one in front.

import type { CSSProperties } from 'react';
import { shapeOf } from '../ui/Thing';
import { REFUNDS } from './texts';

const nth = (n: number) => ({ '--n': n }) as CSSProperties;

/** A sheet of questions: two things to tap, one of them ticked, and the line with the result. */
export function Questions() {
  return (
    <svg viewBox="0 0 400 320" focusable="false">
      <g transform="rotate(-4 200 160)">
        <rect className="d" x="96" y="22" width="232" height="288" rx="16" />
        <rect className="w" x="82" y="10" width="232" height="288" rx="16" />
        <path className="m" d="M106 34h124v13H106z" />
        <path className="l" d="M106 56h168v8H106z" />
        <rect className="l" x="106" y="82" width="88" height="76" rx="10" />
        <rect className="sk in-part in-part--pop" style={nth(1)} x="106" y="82" width="88" height="76" rx="10" strokeWidth="4" />
        <rect className="l" x="202" y="82" width="88" height="76" rx="10" />
        <g transform="translate(110 92) scale(0.5)">{shapeOf('car')}</g>
        <g transform="translate(206 90) scale(0.5)">{shapeOf('tooth')}</g>
        <g className="in-part in-part--pop" style={nth(2)}>
          <rect className="y" x="174" y="72" width="30" height="30" rx="8" />
          <path className="sk" d="m181 87 6 6 11-12" strokeWidth="4.5" strokeLinecap="round" strokeLinejoin="round" />
        </g>
        <g className="in-part" style={nth(4)}>
          <path className="l" d="M106 178h76v8h-76z" />
          <path className="m" d="M250 178h40v8h-40z" />
        </g>
        <g className="in-part" style={nth(5)}>
          <path className="l" d="M106 200h98v8h-98z" />
          <path className="m" d="M238 200h52v8h-52z" />
        </g>
        <g className="in-part in-part--sweep" style={nth(7)}>
          <path className="y" d="M100 228h196v44H100z" />
          <path className="k" d="M114 246h58v9h-58zM216 242h66v16h-66z" />
        </g>
      </g>
    </svg>
  );
}

const COLUMNS = 5;
/** So many of ten sheets brought money back, rounded to whole ones. */
const PAID_BACK = Math.round((10 * REFUNDS.refunds) / (REFUNDS.refunds + REFUNDS.payments));

/** Ten returns, and a coin on those that brought money back. */
export function Returns() {
  return (
    <svg viewBox="0 0 400 236" focusable="false">
      {Array.from({ length: 10 }, (_, i) => {
        const x = 8 + (i % COLUMNS) * 79;
        const y = 6 + Math.floor(i / COLUMNS) * 118;
        return (
          <g key={i} transform={`translate(${x} ${y})`}>
            <path className="d" d="M6 6h60v84H6z" />
            <path className="w" d="M0 0h60v84H0z" />
            <path className="m" d="M9 11h26v6H9z" />
            <path className="l" d="M9 25h42v5H9zM9 36h34v5H9zM9 47h38v5H9z" />
            {i < PAID_BACK ? (
              <g className="in-part in-part--drop" style={nth(i)}>
                <circle className="k" cx="48" cy="78" r="21" />
                <circle className="y" cx="46" cy="75" r="21" />
                <path className="sk" d="M54 66a11 11 0 1 0 0 18M34 72h15M34 78h13" strokeWidth="4" />
              </g>
            ) : (
              <path className="k" d="M9 64h28v7H9z" />
            )}
          </g>
        );
      })}
    </svg>
  );
}

/** The price on a tag, and the calculation behind it under a magnifying glass. */
export function Price() {
  return (
    <svg viewBox="0 0 400 320" focusable="false">
      <g transform="rotate(5 130 170)">
        <rect className="d" x="42" y="44" width="186" height="248" rx="14" />
        <rect className="w" x="30" y="32" width="186" height="248" rx="14" />
        <path className="m" d="M52 58h74v11H52z" />
        <path className="l" d="M52 84h120v8H52zM68 102h92v8H68zM68 120h110v8H68zM52 138h60v8H52zM68 156h84v8H68zM68 174h104v8H68zM52 192h48v8H52zM52 228h120v8H52zM68 246h70v8H68z" />
      </g>
      <g className="in-part in-part--look" style={nth(3)}>
        <path className="k" d="m142 232 12-10 42 50a9 9 0 0 1-14 12z" />
        <circle className="k" cx="116" cy="192" r="50" />
        <circle className="w" cx="116" cy="192" r="40" />
        <path className="m" d="M90 176h40v9H90z" />
        <path className="y" d="M90 194h50v13H90z" />
      </g>
      <g className="in-part in-part--swing" style={nth(0)}>
        <path className="sk" d="M262 4c-8 24 2 42 20 52" strokeWidth="5" strokeLinecap="round" />
        <path className="d" d="m254 66 36-26 100 20a8 8 0 0 1 6 9l-16 86a8 8 0 0 1-9 6L254 140a8 8 0 0 1-6-9z" transform="translate(-4 8)" />
        <path className="y" d="m250 62 38-26 100 20a8 8 0 0 1 6 9l-16 86a8 8 0 0 1-9 6l-119-21a8 8 0 0 1-6-9z" />
        <circle className="k" cx="284" cy="57" r="8" />
        <text className="k in-price" x="319" y="121" textAnchor="middle" transform="rotate(11 319 108)">
          0 €
        </text>
      </g>
    </svg>
  );
}
