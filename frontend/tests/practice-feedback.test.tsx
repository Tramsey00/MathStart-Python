import { render } from '@testing-library/react';
import { expect, test } from 'vitest';
import { PracticeFeedback } from '../src/features/lesson-practice/practice-flow-editor';

test('preserves individual prose and renders math without interpreting HTML', () => {
  const explanation = 'В сумме 2x + 5 потерялся знак. Сравни обе части. Проверь долю 1/3.';
  const {container, rerender} = render(<PracticeFeedback analysis={{
    title: 'Ошибка знака', error_step: 2, error_fragment: '2x = 20 + 5', explanation
  }}/>);
  expect(container.querySelector('h4')?.textContent).toBe('Разберём ошибку');
  expect(container.querySelector('.practice-flow-error-type')?.textContent).toBe('Ошибка знака');
  const body = container.querySelector('p:last-child')!;
  expect(body.textContent?.replace(/\s/g, '')).toContain('Всумме2x+5потерялсязнак.Сравниобечасти.Проверьдолю');
  expect(body.querySelector('math mfrac')).toBeTruthy();
  rerender(<PracticeFeedback analysis={{
    title: 'Ошибка переноса', error_step: 3, error_fragment: null, explanation: '<img src=x>'
  }}/>);
  expect(container.querySelector('img')).toBeNull();
  expect(container.querySelector('.ms-math-row')).toBeNull();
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
