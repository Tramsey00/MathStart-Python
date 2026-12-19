import { fireEvent, render, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import { PracticeFeedback, PracticeFlowEditor, watchAnalysis } from '../src/features/lesson-practice/practice-flow-editor';
import type { PublicExercise } from '../src/shared/exercise/dispatcher';
import { AttemptHistoryRow, type HistoryItem } from '../src/features/identity/account-attempt-history';

vi.mock('../src/shared/api/client', () => ({
  createApiClient: () => ({call: async () => ({ok: true, value: {data: {id: 7, csrf_token: 'fake'}}})}),
}));

vi.mock('../src/features/lesson-practice/solution-editor', async () => {
  const {useImperativeHandle} = await import('react');
  return {SolutionEditor({ref, document}: {ref: React.Ref<unknown>; document: unknown}) {
    useImperativeHandle(ref, () => ({readSnapshot: () => document}));
    return <div data-testid="solution"/>;
  }};
});

vi.mock('../src/shared/api/attempt-client', () => ({
  createAttemptClient: () => ({call: async () => ({ok: true, value: {data: {
    id: 'attempt', draft: {payload: {answer: '13'}}, steps: [],
  }}})}),
}));

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

test.each([true, false])('practice keeps one submission and selects the right feedback, analysis=%s', async available => {
  const exercise = {exercise_version: {id: 'version'}, practice_kind: 'ANSWER_AND_SOLUTION',
    practice_flow: 'answer-first-retry-v1'} as PublicExercise;
  const state = {answer: '13', answer_revision: 1, answer_result: 'WRONG', wrong_count: 1,
    solution: {version: 1, paragraphs: [{runs: [{type: 'text', text: 'Ветви направлены вверх'}]}]}};
  const response = (data: unknown) => Response.json({data, meta: {version: 'http-v1'}});
  let finish!: (value: Response) => void;
  const pending = new Promise<Response>(resolve => { finish = resolve; });
  const fetcher = vi.fn(async (url: string) => {
    if (url.endsWith('assess/')) return pending;
    if (url.includes('analysis/?')) return response({pending: available});
    return response({state, next_answer_revision: 2});
  });
  vi.stubGlobal('fetch', fetcher);
  const {container, findByTestId} = render(<PracticeFlowEditor exercise={exercise} owner="7" open onSessionChange={vi.fn()}/>);
  await findByTestId('solution');
  const form = container.querySelector('form')!;
  fireEvent.submit(form);
  fireEvent.submit(form);
  await waitFor(() => expect(fetcher.mock.calls.some(([url]) => url.includes('analysis/?'))).toBe(true));
  expect(container.querySelector('button[type=submit]')?.hasAttribute('disabled')).toBe(true);
  expect(!!container.querySelector('.practice-analysis-pending')).toBe(available);
  finish(response({state: {...state, answer_revision: 2, wrong_count: 2,
    ...(available ? {analysis: {explanation: 'Проверь знак.'}} : {})}, next_answer_revision: 3}));
  await waitFor(() => expect(container.querySelector('button[type=submit]')?.hasAttribute('disabled')).toBe(false));
  expect(fetcher.mock.calls.filter(([url]) => url.endsWith('assess/'))).toHaveLength(1);
  expect(container.querySelector('.practice-analysis-pending')).toBeNull();
  expect(container.textContent?.includes('Разбор ошибки')).toBe(available);
  expect(container.textContent?.includes('Попробуй ещё раз')).toBe(!available);
});

test('only an active reservation starts the indicator and navigation cancels the lookup', async () => {
  vi.useFakeTimers();
  const fetcher = vi.fn().mockResolvedValueOnce(Response.json({data: {pending: false}}))
    .mockResolvedValueOnce(Response.json({data: {pending: true}}));
  vi.stubGlobal('fetch', fetcher);
  const controller = new AbortController();
  const show = vi.fn();
  watchAnalysis('/submitted/', '7', 3, controller.signal, show);
  await vi.advanceTimersByTimeAsync(310);
  expect(show).not.toHaveBeenCalled();
  expect(fetcher.mock.calls[0]?.[0]).toBe('/submitted/analysis/?answer_revision=3');
  await vi.advanceTimersByTimeAsync(700);
  expect(show).toHaveBeenCalledOnce();
  watchAnalysis('/submitted/', '7', 4, controller.signal, show);
  controller.abort();
  await vi.advanceTimersByTimeAsync(2000);
  expect(fetcher).toHaveBeenCalledTimes(2);
});

test('pending status gives way to long paragraphs and MathML', () => {
  const {container, rerender} = render(<PracticeFeedback analysis={null}/>);
  expect(container.textContent).toContain('Анализируем твоё решение');
  expect(container.querySelectorAll('.practice-analysis-pending i')).toHaveLength(3);
  const explanation = 'Проверь знак. '.repeat(100) + '\n\nСравни x^2 ≤ 9, √81 и 1/3. Конец.';
  rerender(<PracticeFeedback analysis={{explanation}}/>);
  expect(container.textContent).not.toContain('Анализируем');
  expect(container.querySelectorAll('.practice-flow-explanation p')).toHaveLength(2);
  for (const tag of ['msup', 'msqrt', 'mfrac']) expect(container.querySelector('math ' + tag)).toBeTruthy();
  expect(container.textContent).toContain('≤');
  expect(container.textContent).toContain('Конец.');
});

test('history loads only the saved explanation inside expanded details', async () => {
  const fetcher = vi.fn().mockResolvedValue(Response.json({data: {analysis: {
    title: 'Ошибка знака', explanation: 'Проверь знак у дроби 1/3.',
  }}}));
  vi.stubGlobal('fetch', fetcher);
  const item = {id: 'attempt', exercise_version: {id: 'version'}, result: {outcome: 'WRONG'},
    created_at: '2026-01-01T10:00:00Z'} as HistoryItem;
  const {container} = render(<ul><AttemptHistoryRow item={item} includeAnalysis/></ul>);
  const button = container.querySelector('button')!;
  expect(fetcher).not.toHaveBeenCalled();
  fireEvent.click(button);
  await waitFor(() => expect(container.querySelector('.attempt-detail .practice-flow-analysis math mfrac')).toBeTruthy());
  expect(container.textContent).toContain('Ошибка знака');
  expect(fetcher.mock.calls[0]?.[0]).toBe('/api/v1/practice/version/submitted/analysis/?attempt_id=attempt');
  fireEvent.click(button);
  fireEvent.click(button);
  expect(fetcher).toHaveBeenCalledOnce();
});

test('preserves individual prose and renders math without interpreting HTML', () => {
  const explanation = 'В сумме 2x + 5 потерялся знак. Сравни обе части. Проверь долю 1/3.';
  const {container, rerender} = render(<PracticeFeedback analysis={{
    title: 'Ошибка знака', error_step: 2, error_fragment: '2x = 20 + 5', explanation
  }}/>);
  expect(container.querySelector('h4')?.textContent).toBe('Разбор ошибки');
  expect(container.querySelector('.practice-flow-error-type')?.textContent).toBe('Ошибка знака');
  const body = container.querySelector('p:last-child')!;
  expect(body.textContent?.replace(/\s/g, '')).toContain('Всумме2x+5потерялсязнак.Сравниобечасти.Проверьдолю');
  expect(body.querySelector('math mfrac')).toBeTruthy();
  rerender(<PracticeFeedback analysis={{
    title: 'Ошибка переноса', error_step: 3, error_fragment: null, explanation: '<img src=x>'
  }}/>);
  expect(container.querySelector('img')).toBeNull();
  expect(container.querySelector('.ms-math-row')).toBeNull();
  rerender(<PracticeFeedback analysis={{title: null, explanation: 'Проверь знак действия.'}}/>);
  expect(container.querySelector('.practice-flow-error-type')).toBeNull();
  expect(container.querySelector('.practice-flow-explanation')?.textContent).toBe('Проверь знак действия.');
});

test('b5a2 keeps the intermediate equality without requiring metadata', () => {
  const explanation = 'Проверь деление. 72 : 8 + 5 = 9 + 5. Сравни со своей записью.';
  const {container} = render(<PracticeFeedback analysis={{explanation}}/>);
  const block = container.querySelector('[role=status]')!;
  expect(block.querySelectorAll('p')).toHaveLength(1);
  const fraction = block.querySelector('math mfrac')!;
  expect(Array.from(fraction.children, node => node.textContent)).toEqual(['72', '8']);
  // MathML represents division by the fraction bar, which has no text node.
  fraction.replaceWith(Array.from(fraction.children, node => node.textContent).join(' : '));
  expect(block.querySelector('p')?.textContent?.replace(/\s/g, '')).toBe(explanation.replace(/\s/g, ''));
});

test('b5a2 original preserves the prose and the inverse check', () => {
  const explanation = 'Подстановка и скобки у тебя выполнены верно: получилось 72 : 8 + 5. Но дальше ты неверно разделил: 72 : 8 не равно 8, а равно 9. Проверить деление просто — умножением: если 8 · 9 = 72, то и 72 : 8 = 9. Действие ты выбрал правильно, просто ошибся в результате деления, поэтому дальше всё пошло неверно.';
  const {container} = render(<PracticeFeedback analysis={{title: 'Арифметическая ошибка', explanation}}/>);
  const body = container.querySelector('p:last-child')!;
  expect(body.querySelectorAll('math').length).toBeGreaterThan(0);
  const fractions = body.querySelectorAll('mfrac');
  for (const fraction of fractions) {
    fraction.replaceWith(Array.from(fraction.children, node => node.textContent).join(' : '));
  }
  expect(body.textContent?.replace(/\s/g, '')).toEqual(explanation.replace(/\s/g, ''));
});
