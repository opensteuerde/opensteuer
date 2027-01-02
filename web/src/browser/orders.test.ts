import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { b } from './texts';

/** jsdom has neither of the two a page needs to fill a field. */
class Transfer {
  files: File[] = [];
  items = { add: (file: File) => this.files.push(file) };
}

const field = (accept: string) => {
  const input = document.createElement('input');
  input.type = 'file';
  if (accept) input.accept = accept;
  const taken: string[] = [];
  Object.defineProperty(input, 'files', { set: (files: File[]) => taken.push(...files.map((f) => f.name)) });
  document.getElementById('root')!.append(input);
  return taken;
};
const pdf = new File(['%PDF'], 'Lohn.pdf', { type: 'application/pdf' });

beforeEach(() => {
  vi.resetModules();
  vi.stubGlobal('DataTransfer', Transfer);
  document.body.innerHTML = '<div id="root"></div>';
  history.replaceState(null, '', '/uebersicht');
});
afterEach(() => vi.unstubAllGlobals());

describe('a file from outside', () => {
  it('goes into the field on screen that takes its kind', async () => {
    const calendar = field('.ics,text/calendar');
    const paper = field('application/pdf,image/jpeg');
    (await import('./orders')).bring(pdf);
    expect(calendar).toEqual([]);
    expect(paper).toEqual(['Lohn.pdf']);
    expect(document.querySelector('.app-waiting')).toBeNull();
  });

  it('never goes into a field that takes backups only', async () => {
    const backup = field('');
    (await import('./orders')).bring(pdf);
    expect(backup).toEqual([]);
  });

  it('waits with a line that says so, and is put in once the field is there', async () => {
    const { bring, takeOrders } = await import('./orders');
    takeOrders();
    bring(pdf);
    expect(document.querySelector('.app-waiting p')!.textContent).toBe(b.waiting.paper('Lohn.pdf'));
    const paper = field('application/pdf');
    await vi.waitFor(() => expect(paper).toEqual(['Lohn.pdf']));
    expect(document.querySelector('.app-waiting')).toBeNull();
  });

  it('can be put away', async () => {
    const { bring, takeOrders } = await import('./orders');
    takeOrders();
    bring(pdf);
    document.querySelector<HTMLButtonElement>('.app-waiting button')!.click();
    const paper = field('application/pdf');
    await new Promise((done) => setTimeout(done));
    expect(paper).toEqual([]);
  });

  it('opens the page of the device if it is a backup', async () => {
    const moved = vi.fn();
    addEventListener('popstate', moved, { once: true });
    (await import('./orders')).bring(new File(['x'], 'opensteuer-2027-01-01.opensteuer'));
    expect(location.pathname).toBe('/geraet');
    expect(moved).toHaveBeenCalledOnce();
  });
});
