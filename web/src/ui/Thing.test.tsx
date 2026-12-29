import { readFileSync } from 'node:fs';
import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { WALLS } from '../flow/picks';
import { Thing, THING_NAMES } from './Thing';
import { TOPIC_THINGS } from './topicThings';

describe('small pictures', () => {
  it('has one for every topic of the catalogue', () => {
    const catalogue = readFileSync('../pakete/app/src/opensteuer_app/catalogue/base.yaml', 'utf-8');
    const topics = [...catalogue.slice(0, catalogue.indexOf('\nscreens:')).matchAll(/- \{id: (\w+), group/g)].map((m) => m[1] as string);
    expect(topics.length).toBeGreaterThan(70);
    expect(topics.filter((id) => !TOPIC_THINGS[id])).toEqual([]);
  });

  it('draws none that nobody uses', () => {
    const used = new Set([...Object.values(TOPIC_THINGS), ...Object.values(WALLS).flatMap((w) => w.picks.map((p) => p.thing))]);
    expect(THING_NAMES.filter((name) => !used.has(name))).toEqual([]);
  });

  it.each(THING_NAMES)('%s has yellow and stays hidden from screen readers', (name) => {
    const { container } = render(<Thing name={name} />);
    expect(container.querySelector('[aria-hidden="true"] :is(.y, .sy)')).not.toBeNull();
  });
});
