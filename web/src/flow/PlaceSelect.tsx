import { useState } from 'react';
import { t } from '../texts';
import type { Question } from '../types';

interface Props {
  id: string;
  options: Question['options'];
  value: string;
  describedBy: string | undefined;
  onChange: (value: string | undefined) => void;
}

const countryOf = (value: string) => value.split('__')[0] as string;

/** A country from an official list and, where the list tells its places apart, the place in a second field. */
export function PlaceSelect({ id, options, value, describedBy, onChange }: Props) {
  // Until the place is chosen there is no answer, only the country on the screen.
  const [waiting, setWaiting] = useState('');
  const country = value ? countryOf(value) : waiting;
  const countries = options.filter((o, i) => options.findIndex((x) => countryOf(x.value) === countryOf(o.value)) === i);
  const places = (of: string) => options.filter((o) => countryOf(o.value) === of);
  const here = country ? places(country) : [];

  const choose = (next: string) => {
    const [first, ...others] = next ? places(next) : [];
    setWaiting(next);
    onChange(first && others.length === 0 ? first.value : undefined);
  };

  const choosePlace = (next: string) => {
    setWaiting(country);
    onChange(next || undefined);
  };

  return (
    <div className="place-select">
      <select id={id} className="ui-input" value={country} aria-describedby={describedBy} onChange={(e) => choose(e.target.value)}>
        <option value="">{t.who.chooseState}</option>
        {countries.map((o) => (
          <option key={o.value} value={countryOf(o.value)}>
            {o.label.split(', ')[0]}
          </option>
        ))}
      </select>
      {here.length > 1 && (
        <select className="ui-input" value={value} aria-label={t.step.place} onChange={(e) => choosePlace(e.target.value)}>
          <option value="">{t.step.place}</option>
          {here.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label.split(', ')[1] ?? o.label}
            </option>
          ))}
        </select>
      )}
    </div>
  );
}
