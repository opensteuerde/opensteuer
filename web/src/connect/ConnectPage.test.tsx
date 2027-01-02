import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EditionContext, type Edition } from '../edition';
import { ConnectPage } from './ConnectPage';
import { c } from './texts';

const COMMAND = 'docker exec -i opensteuer-opensteuer-1 opensteuer-app mcp';
const home = { command: COMMAND, links: { cursor: 'cursor://link', vscode: 'vscode:link' }, same_computer: true, last: null };

function open(answer: object, edition: Edition | null = null) {
  const asked = vi.fn(async () => new Response(JSON.stringify(answer)));
  vi.stubGlobal('fetch', asked);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <EditionContext.Provider value={edition}>
          <ConnectPage />
        </EditionContext.Provider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return { user: userEvent.setup(), asked };
}

afterEach(() => vi.unstubAllGlobals());

describe('ConnectPage', () => {
  it('takes three steps for every assistant and says who gets the answers', async () => {
    const { user } = open(home);
    expect(await screen.findByRole('link', { name: c.steps.claude.button })).toHaveAttribute('href', '/api/connect/opensteuer.mcpb');
    expect(screen.getByText(c.waiting)).toBeVisible();
    for (const [name, sees] of [
      ['Claude', c.sees.claude],
      ['Cursor', c.sees.cursor],
      ['VS Code', c.sees.vscode],
      ['Ein anderer', c.sees.other],
      ['ChatGPT', c.sees.codex],
    ] as const) {
      await user.click(screen.getByRole('button', { name }));
      expect(screen.getByText(sees)).toBeVisible();
      expect(screen.getAllByRole('listitem')).toHaveLength(3);
    }
    await user.click(screen.getByRole('button', { name: 'Cursor' }));
    expect(screen.getByRole('link', { name: c.steps.cursor.button })).toHaveAttribute('href', 'cursor://link');
  });

  it('says plainly that ChatGPT cannot reach a program at home', async () => {
    const { user } = open(home);
    await user.click(await screen.findByRole('button', { name: 'ChatGPT' }));
    expect(screen.getByText(c.chatgpt.title)).toBeVisible();
    expect(screen.getByText(`codex mcp add opensteuer -- ${COMMAND}`)).toBeVisible();
  });

  it('shows who is connected', async () => {
    open({ ...home, last: { name: 'claude-ai', at: '2027-01-01T10:15:00+00:00' } });
    expect(await screen.findByText('Verbunden mit Claude')).toBeVisible();
  });

  it('offers the private ways as an equal choice', async () => {
    const { user } = open(home);
    await user.click(screen.getByRole('button', { name: new RegExp(c.ways[1]!.label) }));
    const links = screen.getAllByRole('link').map((link) => link.getAttribute('href'));
    expect(links).toEqual(['/assistent', '/assistent?mit=local', '/assistent?mit=ionos']);
  });

  it('sends somebody on another device to the computer', async () => {
    open({ ...home, same_computer: false });
    expect(await screen.findByText(c.otherDevice.title)).toBeVisible();
    expect(screen.queryByRole('link', { name: c.steps.claude.button })).toBeNull();
  });

  it('asks nothing in the browser edition and says why it does not work there', () => {
    const { asked } = open(home, { device: null } as unknown as Edition);
    expect(screen.getByText(c.notHere.browser)).toBeVisible();
    expect(asked).not.toHaveBeenCalled();
  });
});
