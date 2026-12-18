import { render } from '@testing-library/react';
import { expect, test } from 'vitest';
import { PracticeFeedback } from '../src/features/lesson-practice/practice-flow-editor';

test('preserves individual prose and renders math without interpreting HTML', () => {
  const explanation = 'В сумме 2x + 5 потерялся знак. Сравни обе части. Проверь долю 1/3.';
  const {container, rerender} = render(<PracticeFeedback analysis={{
    title: 'Ошибка знака', error_step: 2, error_fragment: '2x = 20 + 5', explanation
  }}/>);
  const body = container.querySelector('p:last-child')!;
  expect(body.textContent?.replace(/\s/g, '')).toContain('Всумме2x+5потерялсязнак.Сравниобечасти.Проверьдолю');
  expect(body.querySelector('math mfrac')).toBeTruthy();
  rerender(<PracticeFeedback analysis={{
    title: 'Ошибка переноса', error_step: 3, error_fragment: null, explanation: '<img src=x>'
  }}/>);
  expect(container.querySelector('img')).toBeNull();
  expect(container.querySelector('.ms-math-row')).toBeNull();
});
