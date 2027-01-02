import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { groups } from '../site/groups';
import { Person, PERSON_NAMES } from './Person';

describe('people of the public site', () => {
  it('has one for every group', () => {
    expect(groups.filter((group) => group.person !== group.slug).map((group) => group.slug)).toEqual([]);
  });

  it.each(PERSON_NAMES)('%s has yellow and stays hidden from screen readers', (name) => {
    const { container } = render(<Person name={name} />);
    expect(container.querySelector('[aria-hidden="true"] :is(.y, .sy)')).not.toBeNull();
  });
});
