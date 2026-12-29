import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import type { Question } from '../types';
import { AnsweredLine, shownAnswer } from './AnsweredLine';

const question = (over: Partial<Question>) => ({ key: 'src.s1.x', type: 'number', options: [], text: { label: 'Fahrtage' }, ...over }) as unknown as Question;

describe('AnsweredLine', () => {
  it('shows the answer in words', () => {
    expect(shownAnswer(question({ type: 'yes_no' }), false)).toBe('Nein');
    expect(shownAnswer(question({ type: 'amount' }), '120')).toBe('120 €');
    expect(shownAnswer(question({ type: 'number' }), ' ')).toBe('keine Angabe');
    expect(shownAnswer(question({ month: true }), '3')).toBe('März');
    const options = [{ value: 'a', label: 'Bus' }, { value: 'b', label: 'Bahn' }];
    expect(shownAnswer(question({ type: 'checks', options }), 'a,b')).toBe('Bus, Bahn');
  });

  it('opens its question with one tap', () => {
    const onOpen = vi.fn();
    render(<AnsweredLine question={question({})} draft="210" disabled={false} onOpen={onOpen} />);
    fireEvent.click(screen.getByRole('button', { name: /Fahrtage.*210.*Ändern/ }));
    expect(onOpen).toHaveBeenCalledOnce();
  });
});
