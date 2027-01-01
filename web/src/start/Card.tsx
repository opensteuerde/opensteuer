/** The index card of the case: every answer appears on it right away. It only repeats what was answered. */
import { formatDate } from '../dashboard/model';

export interface OnCard {
  year: number;
  filing?: string;
  name?: string;
  partner?: string;
  birth?: string;
  children?: number;
}

const MAX = 13;
const short = (text: string) => (text.length > MAX ? `${text.slice(0, MAX - 1)}…` : text);

/** Head and shoulders, standing on 0/0. */
export function Person({ x, y, s = 1, tone }: { x: number; y: number; s?: number; tone: string }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${s})`}>
      <g className={`st-part ${tone}`}>
        <circle cx="0" cy="-66" r="22" />
        <path d="M-40 0c2-28 18-40 40-40s38 12 40 40z" />
      </g>
    </g>
  );
}

export function Card({ year, filing, name, partner, birth, children }: OnCard) {
  const two = filing === 'joint' || filing === 'separate';
  const names = [name, filing === 'joint' ? partner : undefined].filter((one): one is string => !!one?.trim()).map(short);
  return (
    <div className="picture st-card" aria-hidden="true">
      <svg viewBox="0 0 480 320" focusable="false">
        <rect className="d" x="104" y="62" width="312" height="200" rx="18" transform="rotate(7 260 162)" />
        <g transform="rotate(-6 236 176)">
          <rect className="w" x="66" y="62" width="340" height="222" rx="18" />
          <path className="l" d="M84 62h304a18 18 0 0 1 18 18v32H66V80a18 18 0 0 1 18-18z" />
          <g key={year} className="st-part">
            <rect className="y" x="302" y="52" width="84" height="44" rx="8" />
            <text className="k st-ink st-ink--year" x="344" y="83" textAnchor="middle">
              {year}
            </text>
          </g>
          <rect className="m" x="88" y="132" width="134" height="128" rx="10" />
          <svg x="88" y="132" width="134" height="128" viewBox="0 0 134 128" overflow="hidden">
            {filing === undefined ? (
              <path className="l" d="M27 128c2-28 18-40 40-40s38 12 40 40zM45 62a22 22 0 1 0 44 0 22 22 0 1 0-44 0z" />
            ) : two ? (
              <>
                <Person key="other" x={92} y={128} s={0.92} tone="l" />
                <Person key="self" x={46} y={128} tone="w" />
              </>
            ) : (
              <Person key="alone" x={67} y={128} s={1.1} tone="w" />
            )}
            {Array.from({ length: children ?? 0 }, (_, i) => (
              <Person key={`child-${i}`} x={67 + (i - ((children ?? 0) - 1) / 2) * 32} y={130} s={0.44} tone="k" />
            ))}
          </svg>
          {names.length > 0 ? (
            names.map((one, i) => (
              <g key={i} className="st-part">
                {i === 0 && <path className="y" d="M240 132h148v32H240z" />}
                <text className="k st-ink" x="249" y={i === 0 ? 156 : 188}>
                  {one}
                </text>
              </g>
            ))
          ) : (
            <path className="l" d="M240 136h132v24H240z" />
          )}
          {birth ? (
            <text key={birth} className="k st-ink st-ink--small st-part" x="249" y={names.length > 1 ? 218 : 194}>
              {`* ${/^\d{4}-/.test(birth) ? formatDate(birth) : birth}`}
            </text>
          ) : (
            names.length < 2 && <path className="l" d="M240 182h104v9H240z" />
          )}
          <path className="l" d="M240 232h124v8H240zM240 248h84v8h-84z" />
        </g>
      </svg>
    </div>
  );
}
