import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, test } from 'vitest';
import { Stations, type Station } from './Stations';

const station = (key: string, state: Station['state'], filled: number): Station => ({ key, name: key, tab: 'job', state, filled, to: `g:${key}` });

test('every area is a link that says its state, and the one on screen is marked', () => {
  render(
    <MemoryRouter>
      <Stations id={7} stations={[station('Person', 'done', 100), station('Arbeit', 'current', 50), station('Familie', 'todo', 0)]} />
    </MemoryRouter>,
  );
  expect(screen.getByRole('link', { name: 'Person, fertig' })).toHaveAttribute('href', expect.stringContaining('/fall/7/los'));
  const current = screen.getByRole('link', { name: 'Arbeit' });
  expect(current).toHaveAttribute('aria-current', 'step');
  expect(current.querySelector('.station-line > span')).toHaveStyle({ width: '50%' });
  expect(screen.getByRole('link', { name: 'Familie, offen' })).toBeInTheDocument();
});
