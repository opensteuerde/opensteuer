// What makes the page look like an app inside the app: it knows where it runs, and the bar with the clock takes the colour of
// what lies below it. The app reads that colour from the theme colour of the page (native/App/Shell/ShellController.swift).

import './app-shell.css';

/** The colour the page has at its upper edge. The shade around an open dialog only darkens it, so nothing changes then. */
function colourAtTop(): string | null {
  const top = document.elementFromPoint(window.innerWidth / 2, 2);
  if (top instanceof HTMLDialogElement && top.getBoundingClientRect().top > 2) return null;
  for (let at = top; at; at = at.parentElement) {
    const { backgroundColor } = getComputedStyle(at);
    // The shade next to an open panel.
    if (/^rgba\(.*, 0\.\d+\)$/.test(backgroundColor)) return null;
    if (!/^rgba\(.*, 0\)$|^transparent$/.test(backgroundColor)) return backgroundColor;
  }
  return getComputedStyle(document.body).backgroundColor;
}

export function dressForApp(): void {
  // An iPad calls itself a Mac; only the touch gives it away.
  document.documentElement.dataset.app = navigator.maxTouchPoints > 0 ? 'touch' : 'mac';
  // Without this the page jumps closer as soon as somebody types. Whoever needs larger text sets it in the system (pageZoom).
  document.querySelector<HTMLMetaElement>('meta[name=viewport]')!.content += ', maximum-scale=1';

  const theme = document.createElement('meta');
  theme.name = 'theme-color';
  document.head.append(theme);
  let planned = 0;
  const look = () => {
    planned ||= requestAnimationFrame(() => {
      planned = 0;
      const colour = colourAtTop();
      if (colour && theme.content !== colour) theme.content = colour;
    });
  };
  new MutationObserver(look).observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-tab', 'class', 'open'] });
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', look);
  addEventListener('scroll', look, { passive: true });
}
