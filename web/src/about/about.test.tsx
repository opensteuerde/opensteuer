import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, test, vi } from 'vitest';
import { AboutPage } from './AboutPage';
import { a } from './texts';

afterEach(() => vi.unstubAllGlobals());

test('version and source of this build', () => {
  render(<AboutPage project={{ version: '1.2.3', source: 'https://example.org/source' }} />);
  expect(screen.getByText('Version 1.2.3')).toBeInTheDocument();
  expect(screen.getByRole('link', { name: a.source })).toHaveAttribute('href', 'https://example.org/source');
});

test('without a public address there is no dead link', () => {
  render(<AboutPage project={{ version: '1.2.3', source: '' }} />);
  expect(screen.queryByRole('link', { name: a.source })).toBeNull();
});

test.each([
  ['# Licenses\nreact: MIT', /react: MIT/],
  ['<!doctype html><html></html>', a.failed],
])('licence texts from %j', async (body, shown) => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(body)));
  render(<AboutPage project={{ version: '1.2.3', source: '' }} />);
  await userEvent.click(screen.getByText(a.show));
  expect(await screen.findByText(shown)).toBeInTheDocument();
});
