import { render } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { t } from '../texts';
import { Picture } from './Picture';

describe('Picture', () => {
  it('has one for every area, hidden from screen readers, with a yellow part', () => {
    for (const group of Object.keys(t.groupNames)) {
      const { container, unmount } = render(<Picture group={group} />);
      expect(container.querySelector('.picture[aria-hidden="true"] svg'), group).not.toBeNull();
      expect(container.querySelector('.y, .sy'), group).not.toBeNull();
      unmount();
    }
  });

  it('draws nothing for an unknown area', () => {
    expect(render(<Picture group="nowhere" />).container).toBeEmptyDOMElement();
  });
});
