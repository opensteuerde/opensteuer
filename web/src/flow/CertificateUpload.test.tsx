import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, beforeAll, describe, expect, it, vi } from 'vitest';
import { catalogue } from '../test-utils';
import type { Question, WageCertificate } from '../types';
import { CertificateUpload } from './CertificateUpload';

const found: WageCertificate = {
  year: 2025,
  employer: 'Muster GmbH',
  employer_address: 'Beispielweg 1, 12345 Musterstadt',
  employee_address: 'Beispielstraße 2, 12345 Musterstadt',
  values: [
    { suffix: 'tax_class', line: '', label: 'Steuerklasse', value: '1' },
    { suffix: 'gross_wage', line: '3', label: 'Bruttoarbeitslohn (Nr. 3)', value: '51266.00' },
  ],
  unread: ['Nr. 6: Kirchensteuer'],
  unseen: [],
  not_covered: [{ line: '20', text: 'Erstattete Verpflegung' }],
};

const answer = (body: unknown, status = 200) => vi.stubGlobal('fetch', vi.fn(async () => new Response(JSON.stringify(body), { status })));
const file = (type = 'application/pdf') => new File(['x'], 'lohn', { type });

const solidarity: Question = { ...catalogue.questions[0]!, key: 'src.s1.solidarity_withheld', type: 'amount', default: '0', text: { label: 'Soli (Nr. 5)', question: '', help: '', where_to_find: '', form: '' } };

function show(name: string | undefined = '', known = { home: false, work: false }) {
  const onAccept = vi.fn(async () => true);
  render(<CertificateUpload year={2025} name={name} disabled={false} questions={[solidarity]} known={known} onAccept={onAccept} />);
  const choose = (chosen: File) => userEvent.setup({ applyAccept: false }).upload(screen.getByLabelText('Bescheinigung hochladen', { selector: 'input' }), chosen);
  return { onAccept, choose };
}

beforeAll(() => {
  HTMLDialogElement.prototype.showModal ??= function showModal(this: HTMLDialogElement) {
    this.setAttribute('open', '');
  };
});
afterEach(() => vi.unstubAllGlobals());

describe('CertificateUpload', () => {
  it('shows everything that was read and stores it only after the confirmation', async () => {
    answer(found);
    const { onAccept, choose } = show();
    await choose(file());
    const dialog = await screen.findByRole('dialog', { name: 'Stimmt das so?' });
    expect(dialog).toHaveTextContent('51.266,00 €');
    expect(dialog).toHaveTextContent('Nr. 6: Kirchensteuer');
    expect(dialog).toHaveTextContent('Nr. 20: Erstattete Verpflegung');
    expect(onAccept).not.toHaveBeenCalled();
    await userEvent.setup().click(within(dialog).getByRole('button', { name: 'Übernehmen' }));
    expect(onAccept).toHaveBeenCalledWith(found, 'Muster GmbH');
    await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument());
  });

  it('offers the printed addresses, but none that is known already', async () => {
    answer(found);
    const { onAccept, choose } = show('', { home: true, work: false });
    await choose(file());
    const dialog = await screen.findByRole('dialog');
    expect(dialog).toHaveTextContent('Adresse des ArbeitgebersBeispielweg 1, 12345 Musterstadt');
    expect(dialog).not.toHaveTextContent('Beispielstraße 2');
    await userEvent.setup().click(within(dialog).getByRole('button', { name: 'Übernehmen' }));
    expect(onAccept).toHaveBeenCalledWith({ ...found, employee_address: null }, 'Muster GmbH');
  });

  it('shows an empty box as 0 only if everything else was legible', async () => {
    answer({ ...found, unread: [] });
    const { onAccept, choose } = show();
    await choose(file());
    expect(await screen.findByRole('dialog')).toHaveTextContent('Soli (Nr. 5)0,00 €');
    await userEvent.setup().click(screen.getByRole('button', { name: 'Abbrechen' }));
    expect(onAccept).not.toHaveBeenCalled();
    answer(found);
    await choose(file());
    expect(await screen.findByRole('dialog')).not.toHaveTextContent('Soli (Nr. 5)');
  });

  it('folds away the lines few people have, and takes no 0 for them', async () => {
    answer({ ...found, unread: [], unseen: ['17', '22b', '23b'] });
    const { choose } = show();
    await choose(file());
    const dialog = await screen.findByRole('dialog');
    const summary = within(dialog).getByText('3 seltene Zeilen nicht sicher gelesen');
    expect(summary.closest('details')).not.toHaveAttribute('open');
    expect(summary.closest('details')).toHaveTextContent('Nr. 17, 22b, 23b');
    expect(dialog).not.toHaveTextContent('Bitte selbst eintragen');
    expect(dialog).not.toHaveTextContent('Soli (Nr. 5)');
  });

  it('asks for the name of a new employer it could not read', async () => {
    answer({ ...found, employer: null });
    const { onAccept, choose } = show();
    await choose(file());
    await userEvent.setup().click(await screen.findByRole('button', { name: 'Übernehmen' }));
    expect(screen.getByText('Bitte den Namen des Arbeitgebers eingeben.')).toBeInTheDocument();
    expect(onAccept).not.toHaveBeenCalled();
  });

  it('refuses a certificate of another year', async () => {
    answer({ ...found, year: 2024 });
    const { choose } = show();
    await choose(file());
    expect(await screen.findByRole('alert')).toHaveTextContent('für 2024, du machst gerade 2025');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('says what is wrong with a file', async () => {
    answer({ detail: 'encrypted' }, 422);
    const { choose } = show();
    await choose(file());
    expect(await screen.findByRole('alert')).toHaveTextContent('Passwort');
    await choose(file('text/plain'));
    expect(await screen.findByRole('alert')).toHaveTextContent('PDF, JPG und PNG');
  });
});
