import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it } from 'vitest';
import { trackInputModality } from './focus';

let stop: (() => void) | undefined;
afterEach(() => stop?.());

describe('input modality', () => {
  it('is pointer after a click and keyboard after Tab', async () => {
    const user = userEvent.setup();
    stop = trackInputModality();
    render(<button type="button">Weiter</button>);
    await user.tab();
    expect(document.documentElement.dataset.modality).toBe('keyboard');
    await user.click(screen.getByRole('button'));
    expect(document.documentElement.dataset.modality).toBe('pointer');
  });

  it('does not count typing as keyboard navigation', async () => {
    const user = userEvent.setup();
    stop = trackInputModality();
    render(<input aria-label="Name" />);
    await user.click(screen.getByRole('textbox'));
    await user.keyboard('Anna{Enter}');
    expect(document.documentElement.dataset.modality).toBe('pointer');
  });
});
