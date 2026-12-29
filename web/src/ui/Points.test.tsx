import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import { readFileSync } from 'node:fs';
import { bt } from '../bank/texts';
import { texts as a } from '../assistant/texts';
import { t } from '../texts';
import { Points } from './Points';
import type { IconName } from './Icon';

test('each line has its own sign', () => {
  const { container } = render(<Points items={[...t.certificate.notes, ...bt.points, ...a.setup.points]} />);
  expect(screen.getAllByRole('listitem')).toHaveLength(6);
  expect(container.querySelectorAll('svg')).toHaveLength(6);
});

test('the signs of the disclaimer, which come from the server, exist', () => {
  const yaml = readFileSync('../pakete/app/src/opensteuer_app/disclaimer.yaml', 'utf-8');
  const icons = [...yaml.matchAll(/icon: (\w+)/g)].map((m) => m[1] as IconName);
  expect(icons.length).toBeGreaterThan(2);
  const { container } = render(<Points large items={icons.map((icon) => [icon, `Zeile ${icon}`])} />);
  expect(container.querySelectorAll('svg')).toHaveLength(icons.length);
});
