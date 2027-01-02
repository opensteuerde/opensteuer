import { afterEach, beforeEach, expect, it, vi } from 'vitest';

import { dressForApp } from './dress';

const meta = document.createElement('meta');
meta.name = 'viewport';
document.head.append(meta);

beforeEach(() => {
  vi.stubGlobal('matchMedia', () => new EventTarget());
});

afterEach(() => {
  vi.unstubAllGlobals();
  delete window.textSize;
});

it('keeps the width of the device at the usual text size', () => {
  dressForApp();
  expect(meta.content).toBe('width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover, interactive-widget=resizes-content');
});

it('gives the page fewer and larger pixels when the text gets larger', () => {
  dressForApp();
  window.textSize = { size: 1.6, width: 440 };
  dispatchEvent(new Event('textsize'));
  expect(meta.content).toContain('width=275, initial-scale=1.6, minimum-scale=1.6, maximum-scale=1.6');
});
