import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EditionContext, type Edition } from '../edition';
import { readChoice } from './choice';
import { ADAPTERS } from './providers';
import { fish } from './providers/fish';
import { Setup } from './Setup';
import { v } from './texts';

const s = v.setup;
const nothing = { host: null, local: false, listens: false, speaks: false, has_key: false, url: '', voice: '' };

/** The program at home; `refuse` is its answer to a choice. */
function home({ refuse, known = {} }: { refuse?: string; known?: object } = {}) {
  const calls: { call: string; body: unknown }[] = [];
  vi.stubGlobal('fetch', async (url: string, init?: RequestInit) => {
    const call = `${init?.method ?? 'GET'} ${url.replace('/api/assistant/speech', '')}`;
    calls.push({ call, body: init?.body ? JSON.parse(init.body as string) : undefined });
    if (refuse && init?.method === 'PUT') return Response.json({ detail: refuse }, { status: 422 });
    return Response.json({ offered: true, providers: { compatible: nothing, fish: nothing, ...known } });
  });
  return calls;
}

function open(device = true, edition: Edition | null = null) {
  if (device) {
    vi.stubGlobal('SpeechRecognition', { available: () => Promise.resolve('available') });
    vi.stubGlobal('speechSynthesis', { getVoices: () => [{ lang: 'de-DE', localService: true }] });
  }
  const onReady = vi.fn();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <EditionContext value={edition}>
        <Setup onReady={onReady} />
      </EditionContext>
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), onReady };
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe('the choice of who listens and speaks', () => {
  it('needs one tap where the device can do both', async () => {
    const calls = home();
    const { user, onReady } = open();
    expect(await screen.findByText(`${s.way('Dein Gerät', 'Dein Gerät')} ${s.stays}`)).toBeVisible();
    expect(screen.queryByRole('group')).toBeNull();
    await user.click(screen.getByRole('button', { name: s.begin }));
    await waitFor(() => expect(onReady).toHaveBeenCalled());
    expect(calls.map(({ call }) => call)).toEqual(['GET ']);
  });

  it('mixes the ears of the device with a voice from outside, after a yes for the voice alone', async () => {
    const calls = home();
    const { user, onReady } = open();
    await user.click(await screen.findByRole('button', { name: s.other }));
    const voices = screen.getByRole('group', { name: s.roles.speak });
    await user.click(within(voices).getByRole('button', { name: new RegExp(`^${fish.name}`) }));
    await user.type(screen.getByLabelText(fish.fields?.key?.label as string), 'made-up-key');
    await user.click(screen.getByRole('button', { name: s.begin }));
    expect(screen.getByRole('alert')).toHaveTextContent(s.errors.not_agreed as string);
    expect(calls).toHaveLength(1);

    await user.click(screen.getByRole('checkbox', { name: new RegExp(s.agree.speak(fish.name)) }));
    await user.click(screen.getByRole('button', { name: s.begin }));
    await waitFor(() => expect(onReady).toHaveBeenCalled());
    expect(calls.at(-1)).toEqual({ call: 'PUT /fish', body: { listen: false, speak: true, agreed: true, key: 'made-up-key', voice: fish.fields?.voice?.offered?.[0]?.value } });
    expect(readChoice()).toEqual({ listen: 'device', speak: 'fish', agreed: { fish: fish.name }, sensitive: false });
    expect(JSON.stringify({ ...localStorage })).not.toContain('made-up-key');
  });

  it('says what is wrong with a key and keeps nothing', async () => {
    home({ refuse: 'invalid_key' });
    const { user, onReady } = open();
    await user.click(await screen.findByRole('button', { name: s.other }));
    await user.click(within(screen.getByRole('group', { name: s.roles.listen })).getByRole('button', { name: new RegExp(`^${fish.name}`) }));
    await user.click(screen.getByRole('checkbox', { name: new RegExp(s.agree.listen(fish.name)) }));
    await user.click(screen.getByRole('button', { name: s.begin }));
    expect(await screen.findByRole('alert')).toHaveTextContent(s.errors.invalid_key as string);
    expect(onReady).not.toHaveBeenCalled();
    expect(readChoice().listen).toBe('device');
  });

  it('offers in the browser edition who answers a page, and says what works when one does not', async () => {
    home({ refuse: 'unreachable' });
    const { user } = open(true, { device: null, reminder: null, localHelp: null, onPhone: false });
    await user.click(await screen.findByRole('button', { name: s.other }));
    const voices = within(screen.getByRole('group', { name: s.roles.speak }));
    for (const { name, can } of ADAPTERS.filter(({ id, needs }) => id !== 'browser' && needs !== 'host')) expect(voices.queryAllByRole('button', { name: new RegExp(`^${name}`) })).toHaveLength(can.browserEdition ? 1 : 0);
    await user.click(voices.getByRole('button', { name: /^Eigener Sprachserver/ }));
    await user.type(screen.getByLabelText('Adresse deines Sprachservers'), 'http://127.0.0.1:9');
    await user.click(screen.getByRole('button', { name: s.begin }));
    expect(await screen.findByRole('alert')).toHaveTextContent(s.unreachablePage);
  });

  it('asks for a yes for an address outside, not for one at home', async () => {
    home();
    const { user } = open(false);
    // Nobody can listen yet, and a server of one's own is never suggested.
    expect(await screen.findByText(s.none)).toBeVisible();
    expect(screen.queryByRole('button', { name: s.begin })).toBeNull();
    await user.click(screen.getByRole('button', { name: s.other }));
    await user.click(within(screen.getByRole('group', { name: s.roles.listen })).getByRole('button', { name: /^Eigener Sprachserver/ }));
    const address = screen.getByLabelText('Adresse deines Sprachservers');
    await user.type(address, 'http://192.168.1.5:8000');
    expect(screen.queryByRole('checkbox')).toBeNull();
    await user.clear(address);
    await user.type(address, 'https://speech.example.org');
    expect(screen.getByRole('checkbox', { name: /speech\.example\.org/ })).not.toBeChecked();
  });

  it('suggests a service with a key and a yes, without asking again', async () => {
    const calls = home({ known: { fish: { ...nothing, host: 'api.fish.audio', speaks: true, has_key: true }, compatible: { ...nothing, host: 'nas', local: true, listens: true, speaks: true, url: 'http://nas' } } });
    const { user, onReady } = open();
    expect(await screen.findByText(`${s.way('Dein Gerät', fish.name)} ${s.stays}`)).toBeVisible();
    expect(screen.queryByRole('checkbox')).toBeNull();
    await user.click(screen.getByRole('button', { name: s.begin }));
    await waitFor(() => expect(onReady).toHaveBeenCalled());
    expect(calls.at(-1)).toEqual({ call: 'PUT /fish', body: { listen: false, speak: true, agreed: true, voice: fish.fields?.voice?.offered?.[0]?.value } });
  });

  it('takes everything back, with the keys', async () => {
    const calls = home({ known: { fish: { ...nothing, has_key: true } } });
    const { user } = open();
    const others = await screen.findByRole('button', { name: s.other });
    expect(screen.queryByRole('button', { name: s.revoke })).toBeNull();
    await user.click(others);
    await user.click(screen.getByRole('button', { name: s.revoke }));
    expect(await screen.findByText(s.revoked)).toBeVisible();
    expect(calls.map(({ call }) => call)).toContain('DELETE /fish');
  });
});
