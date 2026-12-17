import {afterEach, expect, it, vi} from 'vitest';
import {render, screen} from '@testing-library/react';
import {Adaptive} from '../src/features/lesson-practice/adaptive';

vi.mock('../src/features/identity/session',()=>({useSession:()=>({sessionChanged:vi.fn()})}));
afterEach(()=>{vi.unstubAllGlobals()});

it.each([5,6,7,8,9,10])('links to recommended grade %i', async selected=>{
  const items=[5,6,7,8,9,10,selected].map(grade=>({grade,title:'Тема '+grade,
    result:grade===selected?'wrong':'correct',url:'/materials/topic-'+grade}));
  const run={score:null,unassigned:0,policy:'general-v2',error_count:2,name:null,grade:selected,items,exercise:null,end:'NO_CANDIDATE',back:'/materials'};
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({meta:{version:'http-v1'},
    data:{token:'token',run,diagnostic:null,offers:[]}}))));
  render(<Adaptive owner="1"/>);
  expect(await screen.findByText('Рекомендуем начать с '+selected+' класса')).toBeTruthy();
  expect(screen.getAllByText('Тема '+selected)).toHaveLength(1);
  expect(screen.getAllByText('Ошибка · стоит повторить')).toHaveLength(2);
  expect(screen.getAllByText(/^[0-9]+ класс$/)).toHaveLength(6);
  expect(screen.getByText('Открыть '+selected+' класс').closest('a')?.getAttribute('href')).toBe('/materials?grade='+selected+'-klass');
});

it.each(['general-v1','general-v2'])('keeps skip history for %s', async policy=>{
  const items=Array.from({length:10},(_,i)=>({grade:5+i%6,title:'Задание '+i,result:'skip',url:null}));
  const error_count=policy==='general-v2'?10:0;
  const run={score:null,unassigned:0,policy,error_count,name:null,grade:null,items,exercise:null,end:'LIMIT_REACHED',back:'/materials'};
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(JSON.stringify({meta:{version:'http-v1'},
    data:{token:'token',run,diagnostic:null,offers:[]}}))));
  render(<Adaptive owner="1"/>);
  expect(await screen.findByText(/Все задания пропущены/)).toBeTruthy();
  expect(screen.getByText('Ошибок в диагностике — '+error_count+'.')).toBeTruthy();
  expect(screen.queryAllByText(/Пропущено · ошибка/)).toHaveLength(error_count);
  expect(screen.queryByText(/Рекомендуем начать/)).toBeNull();
});
