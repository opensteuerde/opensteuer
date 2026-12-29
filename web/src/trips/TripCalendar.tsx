// Picks the days of a trip with taps: the first and the last one, or every single day somebody was there.

import { useState } from 'react';
import { daysInMonth, weekdayOf } from '../car/days';
import { ct } from '../car/texts';
import { Button, Icon } from '../ui';
import { showDay } from './trip';
import { tt } from './texts';

const text = tt.form;
const monthFormat = new Intl.DateTimeFormat('de-DE', { month: 'long', year: 'numeric', timeZone: 'UTC' });
const dayFormat = new Intl.DateTimeFormat('de-DE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });

interface Props {
  year: number;
  /** The chosen days in order: all of a trip, or the single ones. */
  chosen: string[];
  /** Whether the days belong together. */
  joined: boolean;
  /** Days of other trips. */
  taken: Set<string>;
  /** The month to begin with, "2025-03". */
  opens: string;
  describedBy?: string;
  onPick: (day: string) => void;
}

/** December of the year before to January of the year after: a trip may go over New Year. */
const position = (year: number, month: string) => (Number(month.slice(0, 4)) - year) * 12 + Number(month.slice(5, 7));

export function TripCalendar({ year, chosen, joined, taken, opens, describedBy, onPick }: Props) {
  const [at, setAt] = useState(() => Math.min(Math.max(position(year, opens), 0), 13));
  const first = new Date(Date.UTC(year, at - 1, 1));
  const days = daysInMonth(first.getUTCFullYear(), first.getUTCMonth() + 1);
  const on = new Set(chosen);
  const [from, to] = [chosen[0], chosen.at(-1)];
  return (
    <div className="trip-calendar">
      <div className="trip-month">
        <Button variant="quiet" disabled={at <= 0} aria-label={text.monthBefore} onClick={() => setAt(at - 1)}>
          <Icon name="back" size={20} />
        </Button>
        <strong aria-live="polite">{monthFormat.format(first)}</strong>
        <Button variant="quiet" disabled={at >= 13} aria-label={text.monthAfter} onClick={() => setAt(at + 1)}>
          <Icon name="next" size={20} />
        </Button>
      </div>
      <div className="trip-days" role="group" aria-label={monthFormat.format(first)} aria-describedby={describedBy}>
        {ct.days.short.map((name) => (
          <span key={name} aria-hidden="true">
            {name}
          </span>
        ))}
        {days.map((day, i) => {
          const weekday = weekdayOf(day);
          const pressed = on.has(day);
          return (
            <button
              key={day}
              type="button"
              style={i === 0 ? { gridColumnStart: weekday + 1 } : undefined}
              data-free={weekday > 4 || undefined}
              data-taken={taken.has(day) || undefined}
              // A trip is one band from the first to the last day.
              data-band={pressed && joined && from !== to ? (day === from ? 'from' : day === to ? 'to' : 'in') : undefined}
              aria-pressed={pressed}
              aria-label={`${dayFormat.format(new Date(day))}${taken.has(day) ? `, ${text.taken}` : ''}`}
              title={taken.has(day) ? `${showDay(day)}, ${text.taken}` : undefined}
              onClick={() => onPick(day)}
            >
              {i + 1}
            </button>
          );
        })}
      </div>
    </div>
  );
}
