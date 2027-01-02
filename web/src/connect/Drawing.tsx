/** One small picture per step, in the flat shapes of ui/Picture.tsx. Decoration only, the step says the same in words. */

import type { ReactNode } from 'react';

const DRAWINGS = {
  // A file that comes down into a tray.
  get: (
    <>
      <path className="l" d="M30 66h100v26H30z" />
      <path className="w" d="M56 8h34l16 16v46H56z" />
      <path className="m" d="M90 8l16 16H90z" />
      <path className="y" d="M74 30h14v16h10L81 62 64 46h10z" />
      <path className="d" d="M30 66h22l6 10h44l6-10h22v28H30z" />
    </>
  ),
  // A window with one button to press.
  allow: (
    <>
      <rect className="w" x="22" y="10" width="116" height="80" rx="8" />
      <path className="m" d="M30 10h100a8 8 0 0 1 8 8v6H22v-6a8 8 0 0 1 8-8z" />
      <path className="l" d="M36 36h62v6H36zM36 48h44v6H36z" />
      <rect className="y" x="82" y="62" width="44" height="18" rx="6" />
      <path className="k" d="M90 69h28v4H90z" />
      <path className="k" d="M112 74l16 8-7 2-3 7z" />
    </>
  ),
  // Something said and the answer to it.
  ask: (
    <>
      <path className="y" d="M62 10h70a8 8 0 0 1 8 8v22a8 8 0 0 1-8 8h-4l2 10-14-10H62a8 8 0 0 1-8-8V18a8 8 0 0 1 8-8z" />
      <path className="k" d="M66 22h56v4H66zM66 32h38v4H66z" />
      <path className="w" d="M28 52h56a8 8 0 0 1 8 8v20a8 8 0 0 1-8 8H42L28 98l2-10a8 8 0 0 1-10-8V60a8 8 0 0 1 8-8z" />
      <path className="m" d="M32 64h46v4H32zM32 74h30v4H32z" />
    </>
  ),
} satisfies Record<string, ReactNode>;

export type DrawingName = keyof typeof DRAWINGS;

export function Drawing({ name }: { name: DrawingName }) {
  return (
    <div className="picture connect-picture" aria-hidden="true">
      <svg viewBox="0 0 160 100" focusable="false">
        {DRAWINGS[name]}
      </svg>
    </div>
  );
}
