// The days somebody drove to work: whole weekdays with one tap, then single days month by month.

import { useId, useState } from 'react';
import { t } from '../texts';
import { Button, ChoiceGroup, Icon } from '../ui';
import { daysInMonth, daysOf, monthOf, valueOf, weekdayOf, weekdaysIn } from './days';
import { ct } from './texts';
import './car.css';

const text = ct.days;
const NONE = 'none';
const WORKDAYS = [0, 1, 2, 3, 4];
const dayFormat = new Intl.DateTimeFormat('de-DE', { weekday: 'long', day: 'numeric', month: 'long', timeZone: 'UTC' });

interface Props {
  year: number;
  /** Months with a car. */
  months: number[];
  holidays: string[];
  /** ISO dates joined by commas, "none", or empty while nothing was said. */
  value: string;
  disabled: boolean;
  onChange: (value: string) => void;
}

export function DayPicker({ year, months, holidays, value, disabled, onChange }: Props) {
  const id = useId();
  const chosen = new Set(daysOf(value));
  const inMonth = (month: number) => [...chosen].filter((day) => monthOf(day) === month).length;
  const [month, setMonth] = useState(months[0] ?? 1);
  const days = daysInMonth(year, month);

  /** Counts as chosen while most of these days are marked, so that a day of leave does not undo it. */
  const usual = WORKDAYS.filter((weekday) => {
    const all = weekdaysIn(year, months, weekday, holidays);
    return all.length > 0 && 2 * all.filter((day) => chosen.has(day)).length > all.length;
  });
  const fill = (weekday: number) => {
    const all = weekdaysIn(year, months, weekday, holidays);
    onChange(valueOf(usual.includes(weekday) ? [...chosen].filter((day) => weekdayOf(day) !== weekday) : [...chosen, ...all]));
  };
  const toggle = (day: string) => onChange(valueOf(chosen.has(day) ? [...chosen].filter((d) => d !== day) : [...chosen, day]));

  return (
    <div className="day-picker">
      <div className="day-usual">
        <span id={`${id}-usual`}>{text.usual}</span>
        <ChoiceGroup
          labelledBy={`${id}-usual`}
          options={WORKDAYS.map((n) => ({ value: n, label: text.short[n] as string, name: `${text.short[n]} (${text.weekdays[n]})` }))}
          selected={usual}
          disabled={disabled}
          onToggle={fill}
        />
        <p className="meta">{text.usualHint}</p>
      </div>
      <div className="day-months" role="group" aria-label={text.month}>
        {text.shortMonths.map((name, i) => {
          const count = inMonth(i + 1);
          // A day outside the months of the car must still be reachable, to take it away.
          const open = months.includes(i + 1) || count > 0;
          return (
            <button key={name} type="button" aria-pressed={month === i + 1} disabled={disabled || !open} onClick={() => setMonth(i + 1)}>
              <span>{name}</span> <strong className={count === 0 ? 'day-zero' : undefined}>{open ? count : '–'}</strong> {open && <span className="sr-only">{text.unit(count)}</span>}
            </button>
          );
        })}
      </div>
      <div className="day-grid" role="group" aria-label={`${t.commute.months[month - 1]} ${year}`}>
        {text.short.map((name) => (
          <span key={name} aria-hidden="true">
            {name}
          </span>
        ))}
        {days.map((day, i) => {
          const holiday = holidays.includes(day);
          return (
            <button
              key={day}
              type="button"
              style={i === 0 ? { gridColumnStart: weekdayOf(day) + 1 } : undefined}
              className={holiday || weekdayOf(day) > 4 ? 'day-free' : undefined}
              aria-pressed={chosen.has(day)}
              aria-label={`${dayFormat.format(new Date(day))}${holiday ? `, ${text.holiday}` : ''}`}
              disabled={disabled || (!months.includes(month) && !chosen.has(day))}
              onClick={() => toggle(day)}
            >
              {i + 1}
            </button>
          );
        })}
      </div>
      <div className="day-foot">
        <strong role="status">{value !== NONE && chosen.size > 0 ? text.total(chosen.size) : ''}</strong>
        {chosen.size === 0 && (
          <Button aria-pressed={value === NONE} disabled={disabled} onClick={() => onChange(value === NONE ? '' : NONE)}>
            {value === NONE && <Icon name="check" />}
            {text.none}
          </Button>
        )}
      </div>
    </div>
  );
}
