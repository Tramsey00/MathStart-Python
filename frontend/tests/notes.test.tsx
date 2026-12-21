import {fireEvent, render, screen, waitFor} from '@testing-library/react';
import {MemoryRouter} from 'react-router';
import {afterEach, beforeEach, expect, it, vi} from 'vitest';
import {AccountNotes} from '../src/features/notes/account-notes';
import {LessonBookmark} from '../src/features/notes/lesson-bookmark';

const mocks = vi.hoisted(() => ({read: vi.fn(), session: vi.fn(), write: vi.fn()}));
vi.mock('../src/shared/api/safe-read', () => ({safeRead: mocks.read}));
vi.mock('../src/features/identity/session', () => ({
  useSession: mocks.session,
  api: {call: async () => ({ok:true, value:{data:{csrf_token:'token'}}})},
}));

const topic = {title:'Дроби', slug:'drobi', url:'/materials/5-math-1', subject:'Математика',
  grade:5, created_at:'2026-10-12T12:00:00Z', comment:''};
const reply = (data:unknown) => Response.json({data, meta:{version:'http-v1', request_id:'test'}});
const account = (owner='1') => <MemoryRouter><AccountNotes owner={owner}/></MemoryRouter>;
const click = (name:string) => fireEvent.click(screen.getByRole('button', {name}));

beforeEach(() => {
  vi.stubGlobal('fetch', mocks.write);
  mocks.session.mockReturnValue({status:'ready', user:{id:1}});
});
afterEach(() => {vi.unstubAllGlobals(); vi.resetAllMocks();});

it.each([
  {state:'saved lesson',notes:[topic],name:topic.title,href:topic.url},
  {state:'empty list catalogue',notes:[],name:'К материалам',href:'/materials'},
])('opens the $state with document navigation rather than the private router', async ({notes,name,href}) => {
  mocks.read.mockResolvedValueOnce(reply(notes));
  render(account());
  const link = await screen.findByRole('link', {name});
  expect(link.getAttribute('href')).toBe(href);
  let intercepted: boolean | undefined;
  const observe = (event: MouseEvent) => {
    intercepted = event.defaultPrevented;
    event.preventDefault(); // Keep jsdom from performing the actual document load.
  };
  document.addEventListener('click', observe, {once:true});
  fireEvent.click(link);
  expect(intercepted).toBe(false);
});

it('offers sign-in back to the current lesson without a guest read', () => {
  mocks.session.mockReturnValue({status:'ready', user:null});
  render(<LessonBookmark slug="drobi" path={topic.url}/>);
  const login = screen.getByRole('link');
  expect(new URL(login.getAttribute('href')!, location.origin).searchParams.get('return')).toBe(topic.url);
  expect(mocks.read).not.toHaveBeenCalled();
});

it('reads one topic, saves once and protects the server comment before deletion', async () => {
  mocks.read.mockResolvedValueOnce(reply(null));
  mocks.write.mockResolvedValueOnce(reply({...topic,comment:'Пример'})).mockResolvedValueOnce(reply(null));
  render(<LessonBookmark slug="drobi" path={topic.url}/>);
  fireEvent.click(await screen.findByRole('button',{name:'Добавить в заметки'}));
  await screen.findByText('Добавлено в заметки');
  expect(mocks.read).toHaveBeenCalledWith('/api/v1/notes/drobi/',expect.objectContaining({
    headers:expect.objectContaining({'X-Notes-Owner':'1'}),
  }));
  expect(mocks.write).toHaveBeenCalledWith('/api/v1/notes/drobi/',expect.objectContaining({
    method:'PUT', headers:expect.objectContaining({'X-CSRFToken':'token','X-Notes-Owner':'1'}),
  }));
  const confirm = vi.spyOn(window,'confirm').mockReturnValueOnce(false).mockReturnValueOnce(true);
  click('Убрать из заметок');
  expect(mocks.write).toHaveBeenCalledTimes(1);
  click('Убрать из заметок');
  await screen.findByRole('button',{name:'Добавить в заметки'});
  expect(mocks.write).toHaveBeenLastCalledWith('/api/v1/notes/drobi/',expect.objectContaining({
    method:'DELETE',body:JSON.stringify({comment:'Пример'}),
  }));
  confirm.mockRestore();
});

it('keeps the draft on failure, filters locally, saves and clears the comment', async () => {
  mocks.read.mockResolvedValueOnce(reply([topic]));
  const comment = '<b>Повторить</b>';
  mocks.write.mockRejectedValueOnce(new Error()).mockResolvedValueOnce(reply({...topic,comment}))
    .mockResolvedValueOnce(reply(topic));
  render(account());
  const total = await screen.findByLabelText('Сохранено тем');
  expect(total.textContent).toBe('1');
  fireEvent.click(await screen.findByText('Добавить комментарий'));
  fireEvent.change(screen.getByRole('textbox'),{target:{value:comment}});
  click('Сохранить');
  await screen.findByRole('alert');
  expect(mocks.write).toHaveBeenCalledTimes(1);
  click('6 класс');
  expect(screen.queryByRole('textbox')).toBeNull();
  click('5 класс');
  expect(screen.getByDisplayValue(comment)).toBeTruthy();
  click('Сохранить');
  await screen.findByText(comment);
  click('Изменить комментарий');
  click('Отмена');
  expect(screen.queryByRole('textbox')).toBeNull();
  click('Изменить комментарий');
  click('Удалить комментарий');
  await screen.findByText('Добавить комментарий');
  expect(mocks.read).toHaveBeenCalledTimes(1);
  expect(mocks.write).toHaveBeenLastCalledWith('/api/v1/notes/drobi/',expect.objectContaining({
    method:'PATCH', body:JSON.stringify({comment:''}),
  }));
});

it('cancels native submission and keeps the editor until PATCH acknowledgement', async () => {
  mocks.read.mockResolvedValueOnce(reply([topic]));
  let acknowledge!: (value:Response) => void;
  mocks.write.mockReturnValueOnce(new Promise<Response>(resolve => {acknowledge = resolve;}));
  render(account());
  fireEvent.click(await screen.findByText('Добавить комментарий'));
  fireEvent.change(screen.getByRole('textbox'),{target:{value:'Pending comment'}});
  const form = screen.getByRole('textbox').closest('form')!;
  expect(fireEvent.submit(form)).toBe(false);
  await waitFor(() => expect(mocks.write).toHaveBeenCalledTimes(1));
  expect(mocks.write).toHaveBeenCalledWith('/api/v1/notes/drobi/',expect.objectContaining({
    method:'PATCH',body:JSON.stringify({comment:'Pending comment'}),
  }));
  // The draft's visible text is not proof of a server acknowledgement.
  expect((screen.getByRole('textbox') as HTMLTextAreaElement).value).toBe('Pending comment');
  expect(document.querySelector('.note-comment')).toBeNull();
  acknowledge(reply({...topic,comment:'Pending comment'}));
  await waitFor(() => expect(document.querySelector('.note-comment')?.textContent).toBe('Pending comment'));
  expect(screen.queryByRole('textbox')).toBeNull();
});

it('cancels comment editing without sending a mutation', async () => {
  mocks.read.mockResolvedValueOnce(reply([{...topic,comment:'Saved comment'}]));
  render(account());
  fireEvent.click(await screen.findByText('Изменить комментарий'));
  fireEvent.change(screen.getByRole('textbox'),{target:{value:'Discard this draft'}});
  click('Отмена');
  expect(screen.queryByRole('textbox')).toBeNull();
  expect(document.querySelector('.note-comment')?.textContent).toBe('Saved comment');
  expect(mocks.write).not.toHaveBeenCalled();
});

it('isolates owners and distinguishes a failed response from an empty list', async () => {
  mocks.read.mockResolvedValueOnce(reply([topic])).mockResolvedValueOnce(reply([{...topic,url:'javascript:bad'}]))
    .mockResolvedValueOnce(reply([]));
  const view = render(account());
  await screen.findByText(topic.title);
  view.rerender(account('2'));
  expect(screen.queryByText(topic.title)).toBeNull();
  fireEvent.click(await screen.findByText('Повторить'));
  await waitFor(() => expect(screen.getByRole('link').getAttribute('href')).toBe('/materials'));
});

it('reconciles an out-of-date deletion without replaying the write', async () => {
  mocks.read.mockResolvedValueOnce(reply([topic]))
    .mockResolvedValueOnce(reply({...topic,comment:'Добавлено в другой вкладке'}));
  mocks.write.mockResolvedValueOnce(new Response(null,{status:409}));
  render(account());
  fireEvent.click(await screen.findByRole('button',{name:'Удалить заметку'}));
  await screen.findByText('Добавлено в другой вкладке');
  expect(mocks.write).toHaveBeenCalledTimes(1);
});

it('counts Unicode code points and blocks overly long drafts', async () => {
  mocks.read.mockResolvedValueOnce(reply([topic]));
  render(account());
  const total = await screen.findByLabelText('Сохранено тем');
  expect(total.textContent).toBe('1');
  fireEvent.click(await screen.findByText('Добавить комментарий'));
  const field = screen.getByRole('textbox');
  const save = screen.getByRole('button',{name:'Сохранить'}) as HTMLButtonElement;
  fireEvent.change(field,{target:{value:'𝑥'.repeat(1001)}});
  expect(save.disabled).toBe(true);
  fireEvent.change(field,{target:{value:'𝑥'.repeat(1000)}});
  expect(save.disabled).toBe(false);
});
