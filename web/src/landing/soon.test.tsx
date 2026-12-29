import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { expect, it } from 'vitest';
import { LandingPage } from './LandingPage';
import { l } from './texts';

it('offers nothing to sign up for or open before the start', () => {
  const { container } = render(
    <MemoryRouter>
      <LandingPage soon />
    </MemoryRouter>,
  );
  expect(screen.getAllByText(l.soon.badge)).toHaveLength(2);
  expect(screen.queryByText(l.cta)).toBeNull();
  const targets = [...container.querySelectorAll('a')].map((link) => link.getAttribute('href'));
  expect(targets.filter((href) => !href?.startsWith('#'))).toEqual(['/', '/impressum/', '/datenschutz/']);
  expect(container.querySelector('input[type="email"], form')).toBeNull();
});
