import { render, screen, within } from '@testing-library/react';
import { MemoryRouter } from 'react-router';
import { describe, expect, it } from 'vitest';
import { ResultBar } from './ResultBar';
import { refusal } from '../test-utils';
import type { Refusal, Result } from '../types';

const done = (total: string, status: Result['status'] = 'complete'): Result => ({
  status,
  balance: { income_tax: '0', solidarity: '0', church_tax: '0', total },
  missing: [],
  unsupported: [],
  parameters_unchecked: [],
});

function bar(result: Result | undefined) {
  return (
    <MemoryRouter>
      <ResultBar id={1} result={result} error={undefined} />
    </MemoryRouter>
  );
}

describe('ResultBar', () => {
  it('announces the exact balance as text and labels a refund', () => {
    render(bar(done('-4048.00')));
    expect(screen.getByRole('status', { name: 'Aktuelles Ergebnis' })).toHaveTextContent(/Voraussichtliche Erstattung 4\.048,00/);
  });

  it('marks an estimated result as preliminary', () => {
    render(bar(done('100.00', 'placeholder')));
    expect(screen.getAllByText(/vorläufig/).length).toBeGreaterThan(0);
  });

  it('shows no number while answers are missing', () => {
    render(
      <MemoryRouter>
        <ResultBar id={1} result={{ ...done('0'), status: 'incomplete', balance: null }} error={undefined} open={1} />
      </MemoryRouter>,
    );
    const status = screen.getByRole('status');
    expect(status).toHaveTextContent('Noch kein Ergebnis');
    expect(status).not.toHaveTextContent('€');
  });

  it('never presents an amount as final while steps are open', () => {
    render(
      <MemoryRouter>
        <ResultBar id={1} result={done('-100.00')} error={undefined} open={2} />
      </MemoryRouter>,
    );
    expect(screen.getByRole('status')).toHaveTextContent('Zwischenstand, nicht endgültig');
  });

  it('shows no amount for an unsupported case or an unanswered certificate', () => {
    const { rerender } = render(
      <MemoryRouter>
        <ResultBar id={1} result={done('-100.00')} error={undefined} refusals={[refusal()]} />
      </MemoryRouter>,
    );
    expect(screen.getByRole('status')).not.toHaveTextContent('€');
    rerender(
      <MemoryRouter>
        <ResultBar id={1} result={done('-100.00')} error={undefined} certificateMissing />
      </MemoryRouter>,
    );
    expect(screen.getByRole('status')).not.toHaveTextContent('€');
  });

  it('tells wrong entries from a case without a rule and leads to the reasons', () => {
    const refused = (kind: Refusal['kind']) => (
      <MemoryRouter>
        <ResultBar id={1} result={{ ...done('-100.00'), status: 'unsupported', balance: null }} error={undefined} refusals={[refusal({ kind })]} />
      </MemoryRouter>
    );
    const { rerender } = render(refused('entries'));
    expect(screen.getByRole('link', { name: 'Angaben prüfen' })).toHaveAttribute('href', '/fall/1/los?s=summary');
    rerender(refused('not_covered'));
    expect(screen.getByRole('link', { name: 'Warum kein Ergebnis?' })).toBeInTheDocument();
  });

  it('reports what an answer changed, in both directions, and only between two real results', async () => {
    const { rerender } = render(bar(done('-100.00')));
    expect(screen.queryByText(/für dich/)).not.toBeInTheDocument();
    rerender(bar(done('-350.50')));
    expect(await screen.findByText('+250,50 € für dich')).toBeInTheDocument();
    rerender(bar(done('-300.00')));
    expect(await screen.findByText('−50,50 € für dich')).toBeInTheDocument();
  });
});

it('praises nothing while the result still belongs to the answers before', () => {
  const at = (total: string, missing: boolean, settled: boolean) => (
    <MemoryRouter>
      <ResultBar id={1} result={done(total)} error={undefined} certificateMissing={missing} settled={settled} />
    </MemoryRouter>
  );
  const { rerender } = render(at('2291.00', true, true));
  // The certificate is complete now, its result is on the way.
  rerender(at('2291.00', false, false));
  expect(screen.getByRole('status')).toHaveTextContent('Noch kein Ergebnis');
  rerender(at('-1079.00', false, true));
  expect(screen.getByRole('status')).toHaveTextContent(/1\.079,00/);
  expect(screen.queryByText(/für dich/)).toBeNull();
});
