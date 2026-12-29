import { render, screen } from '@testing-library/react';
import { expect, it, vi } from 'vitest';
import { Crash } from './Crash';

it('shows a way on where a page breaks, never an empty sheet', () => {
  vi.spyOn(console, 'error').mockImplementation(() => undefined);
  const Broken = () => {
    throw new Error('broken');
  };
  render(
    <Crash>
      <Broken />
    </Crash>,
  );
  expect(screen.getByRole('alert')).toHaveTextContent('Hier ging etwas schief');
  expect(screen.getByRole('button', { name: 'Neu laden' })).toBeInTheDocument();
  expect(screen.getByRole('link', { name: 'Zur Startseite' })).toBeInTheDocument();
});
