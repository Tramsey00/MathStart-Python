import {afterEach, expect, it, vi} from 'vitest';
import {render, screen} from '@testing-library/react';
import {Adaptive} from '../src/features/lesson-practice/adaptive';

vi.mock('../src/features/identity/session',()=>({useSession:()=>({sessionChanged:vi.fn()})}));
afterEach(()=>{vi.unstubAllGlobals()});

it.each([5,6,7,8,9,10])('links to recommended grade %i', async selected=>{
  const items=[5,6,7,8,9,10,selected].map(grade=>({grade,title:'Тема '+grade,
    result:grade===selected?'wrong':'correct',url:'/materials/topic-'+grade}));
  const run={name:null,grade:selected,items,exercise:null,end:'NO_CANDIDATE',back:'/materials'};
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({meta:{version:'http-v1'},
    data:{token:'token',run,diagnostic:null,offers:[]}}))));
  render(<Adaptive owner="1"/>);
  expect(await screen.findByText('Рекомендуем начать с '+selected+' класса')).toBeTruthy();
  expect(screen.getAllByText(/^[0-9]+ класс$/)).toHaveLength(6);
  expect(screen.getByText('Открыть '+selected+' класс').getAttribute('href')).toBe('/materials?grade='+selected+'-klass');
});
