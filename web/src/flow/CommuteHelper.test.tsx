import { useState } from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DaysHelper, DistanceHelper } from './CommuteHelper';

const HOME = 'Beispielstraße 2, 12345 Musterstadt';
const WORK = 'Beispielweg 1, 54321 Beispielhausen';
const near = { km: 12, state: 'BY', home: { places: [HOME], chosen: 0 }, work: { places: [WORK], chosen: 0 } };

/** Answers one request after the other; the last answer repeats. */
function server(...answers: { status?: number; body: unknown }[]) {
  const sent: unknown[] = [];
  vi.stubGlobal('fetch', async (_: string, init: RequestInit) => {
    sent.push(JSON.parse(init.body as string));
    const { status = 200, body } = answers[Math.min(sent.length, answers.length) - 1]!;
    return new Response(JSON.stringify(body), { status });
  });
  return sent;
}
afterEach(() => vi.unstubAllGlobals());

const press = (name: string | RegExp) => userEvent.setup().click(screen.getByRole('button', { name }));

function showDistance(home: string, work: string) {
  const onFound = vi.fn();
  function Stand() {
    const [addresses, setAddresses] = useState({ home, work });
    return <DistanceHelper {...addresses} disabled={false} onAddresses={setAddresses} onFound={onFound} />;
  }
  render(<Stand />);
  expect(screen.getByRole('button')).toHaveAttribute('aria-expanded', 'false');
  fireEvent.click(screen.getByRole('button', { name: 'Kilometer ausrechnen lassen' }));
  return onFound;
}

describe('DistanceHelper', () => {
  it('needs one tap when both addresses are known, and sends nothing before it', async () => {
    const sent = server({ body: near });
    const onFound = showDistance(HOME, WORK);
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
    expect(screen.getByText(/an zwei Kartendienste von OpenStreetMap/)).toBeInTheDocument();
    expect(sent).toEqual([]);
    await press('Ausrechnen');
    expect(await screen.findByText('12 km, kürzester Weg')).toBeInTheDocument();
    expect(screen.getByText(`Von ${HOME} nach ${WORK}`)).toBeInTheDocument();
    expect(screen.getByRole('link', { name: '© OpenStreetMap-Mitwirkende' })).toBeInTheDocument();
    expect(sent).toEqual([{ home: HOME, work: WORK }]);
    expect(onFound).toHaveBeenCalledWith(12, 'BY');
  });

  it('asks only for the address that is missing', async () => {
    const sent = server({ body: near });
    showDistance(HOME, '');
    expect(screen.queryByLabelText('Wo wohnst du?')).not.toBeInTheDocument();
    await press('Ausrechnen');
    expect(screen.getByRole('alert')).toHaveTextContent('beide Adressen');
    expect(sent).toEqual([]);
    await userEvent.setup().type(screen.getByLabelText('Wo arbeitest du?'), `${WORK}{Enter}`);
    expect(await screen.findByText('12 km, kürzester Weg')).toBeInTheDocument();
  });

  it('lets the person pick one of several places', async () => {
    const open = { ...near, km: null, home: { places: ['Nord', 'Süd'], chosen: null } };
    const sent = server({ body: open }, { body: near });
    const onFound = showDistance(HOME, WORK);
    await press('Ausrechnen');
    await waitFor(() => expect(screen.getByRole('group', { name: 'Welche Adresse ist dein Zuhause?' })).toBeInTheDocument());
    expect(onFound).not.toHaveBeenCalled();
    await press('Süd');
    expect(await screen.findByText('12 km, kürzester Weg')).toBeInTheDocument();
    expect(sent[1]).toEqual({ home: HOME, work: WORK, home_choice: 1, work_choice: 0 });
  });

  it.each([
    [422, 'work_not_found', 'Die Adresse der Arbeit wurde nicht gefunden'],
    [422, 'no_route', 'trag die Kilometer selbst ein'],
    [503, 'unavailable', 'Das geht gerade nicht'],
  ])('says what to do after %i %s', async (status, detail, message) => {
    server({ status, body: { detail } });
    const onFound = showDistance(HOME, WORK);
    await press('Ausrechnen');
    expect(await screen.findByRole('alert')).toHaveTextContent(message);
    expect(onFound).not.toHaveBeenCalled();
  });
});

describe('DaysHelper', () => {
  const show = (state = 'BW') => {
    const onAccept = vi.fn();
    render(<DaysHelper year={2025} states={[{ value: 'BW', label: 'Baden-Württemberg' }]} state={state} disabled={false} onAccept={onAccept} />);
    return onAccept;
  };

  it('fills in the days only after the confirmation', async () => {
    const sent = server({ body: { workdays: 250, commuting_days: 129, home_office_days: 86 } });
    const onAccept = show();
    const user = userEvent.setup();
    await press('Tage ausrechnen lassen');
    await user.click(screen.getAllByRole('button', { name: '2' })[1]!);
    await user.clear(screen.getByLabelText('Krankheitstage'));
    await user.type(screen.getByLabelText('Krankheitstage'), '5');
    await press('Ausrechnen');
    expect(await screen.findByText('250 Arbeitstage ohne Feiertage − 30 Urlaub − 5 krank = 215 Tage')).toBeInTheDocument();
    expect(sent).toEqual([{ year: 2025, state: 'BW', days_per_week: 5, home_per_week: 2, first_month: 1, last_month: 12, vacation: 30, sick: 5 }]);
    expect(onAccept).not.toHaveBeenCalled();
    await press('Übernehmen');
    expect(onAccept).toHaveBeenCalledWith(expect.objectContaining({ commuting_days: 129, home_office_days: 86 }));
    expect(screen.getByText('Übernommen: 129 Tage hingefahren, 86 Tage zu Hause.')).toBeInTheDocument();
  });

  it('suggests leave that fits the week and the months', async () => {
    show();
    const user = userEvent.setup();
    await press('Tage ausrechnen lassen');
    expect(screen.getByLabelText('Urlaubstage')).toHaveValue('30');
    await user.click(screen.getAllByRole('button', { name: '3' })[0]!);
    expect(screen.getByLabelText('Urlaubstage')).toHaveValue('18');
    await press('Nein');
    await user.selectOptions(screen.getByLabelText('Von'), 'Juli');
    expect(screen.getByLabelText('Urlaubstage')).toHaveValue('9');
    await user.clear(screen.getByLabelText('Urlaubstage'));
    await user.type(screen.getByLabelText('Urlaubstage'), '4');
    await press('Ja');
    expect(screen.getByLabelText('Urlaubstage')).toHaveValue('4');
  });

  it('asks for the state if nobody knows it', async () => {
    const sent = server({ body: { workdays: 250, commuting_days: 220, home_office_days: 0 } });
    show('');
    await press('Tage ausrechnen lassen');
    await press('Ausrechnen');
    expect(screen.getByRole('alert')).toHaveTextContent('Bundesland');
    expect(sent).toEqual([]);
    await userEvent.setup().selectOptions(screen.getByLabelText('In welchem Bundesland arbeitest du?'), 'BW');
    await press('Ausrechnen');
    expect(await screen.findByText('220 Tage hingefahren')).toBeInTheDocument();
  });
});
