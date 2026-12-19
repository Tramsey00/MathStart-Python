import {StrictMode} from 'react';
import {fireEvent, render, renderHook, screen, waitFor} from '@testing-library/react';
import {afterEach, expect, it, vi} from 'vitest';
import {useLessonBank} from '../src/features/lesson-practice/lesson-practice';
import topics from '../src/features/lesson-practice/bank-topics.json';
import {Adaptive} from '../src/features/lesson-practice/adaptive';
import {PracticeWorkspace} from '../src/features/lesson-practice/practice-workspace';
import type {PublicExercise} from '../src/shared/exercise/dispatcher';

const session = {status:'error', user:null, refresh:vi.fn()};
vi.mock('../src/features/identity/session',()=>({useSession:()=>session}));
afterEach(()=>{vi.unstubAllGlobals(); vi.clearAllMocks();});

it('keeps practice reachable during session failure and bank loading',async()=>{
  session.status='error';
  const fetcher=vi.fn(async()=>Response.json({meta:{version:'http-v1',pagination:{next_cursor:null}},data:[]}));
  vi.stubGlobal('fetch',fetcher);
  const {result,rerender}=renderHook(()=>useLessonBank(topics[0]));
  expect(result.current.result?.state).toBe('error');
  expect(fetcher).not.toHaveBeenCalled();
  session.status='ready';
  rerender();
  expect(result.current.result?.state).toBe('loading');
  await waitFor(()=>expect(result.current.result?.state).toBe('ready'));
});

it('loads adaptive once in StrictMode and recovers locally',async()=>{
  const fetcher=vi.fn().mockResolvedValueOnce(new Response(null,{status:400}))
    .mockResolvedValueOnce(Response.json({meta:{version:'http-v1'},data:{token:null,run:null,diagnostic:null,offers:[]}}));
  vi.stubGlobal('fetch',fetcher);
  render(<StrictMode><Adaptive owner="1"/></StrictMode>);
  fireEvent.click(await screen.findByText('Повторить'));
  expect(await screen.findByText('Начать диагностику')).toBeTruthy();
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it('rechecks the session on unauthorized adaptive reads',async()=>{
  vi.stubGlobal('fetch',vi.fn(async()=>new Response(null,{status:401})));
  render(<Adaptive owner="1"/>);
  await waitFor(()=>expect(session.refresh).toHaveBeenCalledTimes(1));
});

it('opens submitted once and refreshes only the visible task on focus',async()=>{
  const exercises=Array.from({length:12},(_,i)=>({id:String(i),exercise_version:{id:String(i)},
    statement:'Задание',pilot_status:'new',practice_flow:'answer-first-retry-v1'} as PublicExercise));
  const fetcher=vi.fn(async()=>new Response(null,{status:400}));
  vi.stubGlobal('fetch',fetcher);
  render(<StrictMode><PracticeWorkspace exercises={exercises} owner="1" selected={null} choose={vi.fn()}
    highlightEquation={false} onSessionChange={vi.fn()}/></StrictMode>);
  await screen.findByText('Не удалось открыть задание.');
  fireEvent.focus(window);
  await waitFor(()=>expect(fetcher).toHaveBeenCalledTimes(2));
});

it('cancels a hidden initial read and preserves a typed answer on return',async()=>{
  const exercises=['first','second'].map(id=>({id,exercise_version:{id},statement:'Задание',
    pilot_status:'new',practice_kind:'ANSWER_ONLY',practice_flow:'answer-first-retry-v1'} as PublicExercise));
  const signals:AbortSignal[]=[];
  vi.stubGlobal('fetch',vi.fn(async (path:string, init:RequestInit)=>{
    signals.push(init.signal!);
    if(path.includes('/second/'))return new Promise<Response>(()=>{});
    return Response.json({meta:{version:'http-v1'},data:{state:{answer:'',answer_revision:0,wrong_count:0}}});
  }));
  const workspace=(selected:string)=><PracticeWorkspace exercises={exercises} owner="1" selected={selected}
    choose={vi.fn()} highlightEquation={false} onSessionChange={vi.fn()}/>;
  const {rerender}=render(workspace('first'));
  fireEvent.change(await screen.findByRole('textbox'),{target:{value:'17'}});
  rerender(workspace('second'));
  await waitFor(()=>expect(signals).toHaveLength(2));
  rerender(workspace('first'));
  expect(signals[1]?.aborted).toBe(true);
  expect((screen.getByRole('textbox') as HTMLInputElement).value).toBe('17');
  rerender(workspace('second'));
  await waitFor(()=>expect(signals).toHaveLength(3));
});
