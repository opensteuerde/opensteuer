import { afterEach, expect, test, vi } from 'vitest';
import { feel } from './haptics';

const vibrate = vi.fn();

function open(touch: boolean) {
  vi.stubGlobal('navigator', { ...navigator, vibrate });
  vi.stubGlobal('matchMedia', () => ({ matches: touch }));
}

afterEach(() => {
  vi.unstubAllGlobals();
  vibrate.mockClear();
});

test('a phone answers a choice with a short vibration', () => {
  open(true);
  feel('select');
  expect(vibrate).toHaveBeenCalledWith(6);
});

test('a computer has nothing to shake', () => {
  open(false);
  feel('done');
  expect(vibrate).not.toHaveBeenCalled();
});
