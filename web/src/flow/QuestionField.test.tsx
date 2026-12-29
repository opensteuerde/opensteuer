import { fireEvent, render, screen } from '@testing-library/react';
import { useState } from 'react';
import { describe, expect, it } from 'vitest';
import { question } from '../test-utils';
import type { Question } from '../types';
import { QuestionField, type Draft } from './QuestionField';

const seen: Draft[] = [];

function Form({ asked, start }: { asked: Question; start?: Draft }) {
  const [value, setValue] = useState<Draft>(start);
  const change = (next: Draft) => {
    seen.push(next);
    setValue(next);
  };
  return <QuestionField question={asked} single={false} value={value} error={undefined} onChange={change} />;
}

const click = (name: string) => fireEvent.click(screen.getByRole('button', { name }));
const pick = (name: string, value: string) => fireEvent.change(screen.getByRole('combobox', { name }), { target: { value } });
const last = () => seen[seen.length - 1];

describe('check list', () => {
  const list = question('a', 'work', {
    type: 'checks',
    options: [{ value: 'x', label: 'Erstens' }, { value: 'y', label: 'Zweitens' }, { value: 'none', label: 'Nichts davon' }],
  });

  it('takes several points in the order of the list, and "nothing" only alone', () => {
    render(<Form asked={list} />);
    click('Zweitens');
    click('Erstens');
    expect(last()).toBe('x,y');
    click('Nichts davon');
    expect(last()).toBe('none');
    click('Zweitens');
    expect(last()).toBe('y');
    expect(screen.getByRole('button', { name: 'Nichts davon' }).getAttribute('aria-pressed')).toBe('false');
    click('Zweitens');
    expect(last()).toBeUndefined();
  });
});

describe('month', () => {
  it('is tapped by its name and kept as a number', () => {
    render(<Form asked={question('a', 'work', { type: 'number', month: true })} />);
    click('März');
    expect(last()).toBe('3');
    expect(screen.getByRole('button', { name: 'März' }).getAttribute('aria-pressed')).toBe('true');
  });
});

describe('list of places', () => {
  const places = question('a', 'work', {
    type: 'choice',
    places: true,
    options: [
      { value: 'frankreich__paris', label: 'Frankreich, Paris' },
      { value: 'frankreich__im_uebrigen', label: 'Frankreich, andere Orte' },
      { value: 'luxemburg', label: 'Luxemburg' },
    ],
  });

  it('asks for the place where the country has several, and has no answer before', () => {
    render(<Form asked={places} />);
    pick('Frage a', 'luxemburg');
    expect(last()).toBe('luxemburg');
    expect(screen.queryByRole('combobox', { name: 'Welcher Ort?' })).toBeNull();
    pick('Frage a', 'frankreich');
    expect(last()).toBeUndefined();
    pick('Welcher Ort?', 'frankreich__paris');
    expect(last()).toBe('frankreich__paris');
    pick('Welcher Ort?', '');
    expect(last()).toBeUndefined();
    expect((screen.getByRole('combobox', { name: 'Frage a' }) as HTMLSelectElement).value).toBe('frankreich');
  });

  it('shows a stored place', () => {
    render(<Form asked={places} start="frankreich__im_uebrigen" />);
    expect((screen.getByRole('combobox', { name: 'Welcher Ort?' }) as HTMLSelectElement).value).toBe('frankreich__im_uebrigen');
  });
});
