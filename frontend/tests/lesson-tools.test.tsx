import {fireEvent, render, screen, within} from '@testing-library/react';
import {expect, it} from 'vitest';
import {LessonContents} from '../src/shared/lesson/lesson-components';

it('keeps the bookmark below the contents toggle and returns focus after cancel', () => {
  render(<LessonContents title="Дроби" catalogueHref="/materials"
    sections={[{id:'one',title:'Введение'}]} bookmark={<button>Заметка</button>}/>);
  const tools = within(screen.getByRole('complementary', {name:'Навигация по уроку'}));
  const toggle = tools.getByRole('button', {name:'Содержание урока'});
  expect(tools.getAllByRole('button')).toEqual([toggle,tools.getByText('Заметка')]);
  const panel = document.querySelector('dialog')!;
  // jsdom does not implement native modal focus management.
  panel.showModal = () => { panel.open = true; };
  panel.close = () => { panel.open = false; };
  toggle.focus();
  fireEvent.click(toggle);
  const close = within(screen.getByRole('dialog')).getByRole('button',{name:'Закрыть содержание'});
  expect(document.activeElement).toBe(close);
  expect(toggle.getAttribute('aria-expanded')).toBe('true');
  expect(within(panel).getByText('Введение').closest('a')?.getAttribute('href')).toBe('#one');
  fireEvent.keyDown(close, {key:'Tab', shiftKey:true});
  expect(document.activeElement?.getAttribute('href')).toBe('#one');
  fireEvent.keyDown(document.activeElement!, {key:'Tab'});
  expect(document.activeElement).toBe(close);
  fireEvent(panel, new Event('cancel', {cancelable:true}));
  expect(toggle.getAttribute('aria-expanded')).toBe('false');
  expect(document.activeElement).toBe(toggle);
});
