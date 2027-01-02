// What the person asks for outside the page, only inside the app: a menu, a shortcut, an action on the icon, a file that was
// opened with the app or dropped onto it (native/App/Features/Orders.swift). A file goes into the field on screen that takes its
// kind. Without one it waits until the person gets there, and a line says so.

import { native } from './native';
import { b } from './texts';
import { DEVICE_PATH } from '../edition';

type Order = { do: 'go'; path: string } | { do: 'help' } | { do: 'file'; name: string; type: string };

const w = b.waiting;
const BACKUP = /\.opensteuer$/i;

/** The router hears of a new address only through the history. */
function go(path: string) {
  // What lies over the page would hide where the person wanted to go.
  for (const open of document.querySelectorAll<HTMLDialogElement>('dialog[open]')) open.close();
  document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true, cancelable: true }));
  if (location.pathname === path) return;
  history.pushState(null, '', path);
  dispatchEvent(new PopStateEvent('popstate'));
}

function takes(input: HTMLInputElement, { name, type }: File): boolean {
  if (input.disabled) return false;
  // Only backups and files of a case go into fields without a list of kinds.
  if (!input.accept) return BACKUP.test(name) || /\.json$/i.test(name);
  return input.accept.split(',').some((kind) => kind === type || (kind.startsWith('.') && name.toLowerCase().endsWith(kind)));
}

function put(file: File): boolean {
  const field = [...document.querySelectorAll<HTMLInputElement>('input[type=file]')].find((input) => takes(input, file));
  if (!field) return false;
  const files = new DataTransfer();
  files.items.add(file);
  field.files = files.files;
  field.dispatchEvent(new Event('change', { bubbles: true }));
  return true;
}

let waiting: File | null = null;
let note: HTMLElement | null = null;

function forget() {
  waiting = null;
  note?.remove();
  note = null;
}

function say(text: string) {
  note?.remove();
  note = document.createElement('div');
  note.className = 'app-waiting';
  note.setAttribute('role', 'status');
  const line = document.createElement('p');
  line.textContent = text;
  const close = document.createElement('button');
  close.type = 'button';
  close.className = 'ui-button ui-button--quiet';
  close.textContent = w.close;
  close.onclick = forget;
  note.append(line, close);
  document.body.append(note);
}

/** Puts a file where it belongs, now or as soon as the person is there. */
export function bring(file: File): void {
  forget();
  if (BACKUP.test(file.name)) go(DEVICE_PATH);
  if (put(file)) return;
  waiting = file;
  if (!BACKUP.test(file.name)) say(/^(application\/pdf|image\/)/.test(file.type) ? w.paper(file.name) : w.other(file.name));
}

/** The help belongs to the page on screen; the button that opens it is the one place that knows. */
function help() {
  const button = document.querySelector<HTMLButtonElement>('.ask');
  if (button) return button.click();
  go('/uebersicht');
  const look = new MutationObserver(() => {
    const found = document.querySelector<HTMLButtonElement>('.ask');
    if (!found) return;
    look.disconnect();
    found.click();
  });
  look.observe(document.body, { subtree: true, childList: true });
}

async function listen() {
  for await (const piece of native.call('orders', new Uint8Array())) {
    const end = piece.indexOf(0x0a);
    const order = JSON.parse(new TextDecoder().decode(piece.subarray(0, end))) as Order;
    if (order.do === 'go') go(order.path);
    else if (order.do === 'help') help();
    else bring(new File([piece.slice(end + 1)], order.name, { type: order.type }));
  }
}

/** Once, after the page is drawn for the first time. */
export function takeOrders(): void {
  new MutationObserver(() => {
    if (waiting && put(waiting)) forget();
  }).observe(document.getElementById('root')!, { subtree: true, childList: true, attributes: true, attributeFilter: ['disabled'] });

  const withFiles = (event: DragEvent) => event.dataTransfer?.types.includes('Files') ?? false;
  const over = (event: DragEvent) => {
    if (!withFiles(event)) return;
    // Otherwise the web view would try to open the file itself.
    event.preventDefault();
    document.documentElement.dataset.dropping = '';
  };
  const gone = () => delete document.documentElement.dataset.dropping;
  addEventListener('dragenter', over);
  addEventListener('dragover', over);
  addEventListener('dragleave', (event) => {
    if (!event.relatedTarget) gone();
  });
  addEventListener('drop', (event) => {
    gone();
    // A field that takes files by itself has done so already.
    if (!withFiles(event) || event.defaultPrevented) return;
    event.preventDefault();
    const file = event.dataTransfer?.files[0];
    if (file) bring(file);
  });
  void listen().catch(() => undefined);
}
