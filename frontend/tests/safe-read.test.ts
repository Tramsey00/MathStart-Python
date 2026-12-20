// @vitest-environment node
import {afterEach, expect, it, vi} from 'vitest';
import {safeRead} from '../src/shared/api/safe-read';
import {createApiClient} from '../src/shared/api/client';

afterEach(()=>{vi.useRealTimers()});

it.each(['1','Thu, 01 Jan 1970 00:00:01 GMT'])('respects Retry-After %s and stops after one retry',async retry=>{
  vi.useFakeTimers();
  vi.setSystemTime(0);
  const fetcher=vi.fn(async()=>new Response(null,{status:503,headers:{'Retry-After':retry}}));
  const result=createApiClient(fetcher).call('get_me',{});
  await vi.advanceTimersByTimeAsync(999);
  expect(fetcher).toHaveBeenCalledTimes(1);
  await vi.advanceTimersByTimeAsync(1000);
  await result;
  expect(fetcher).toHaveBeenCalledTimes(2);
});

it.each(['60','invalid'])('does not retry early when Retry-After is %s',async retry=>{
  const fetcher=vi.fn(async()=>new Response(null,{status:503,headers:{'Retry-After':retry}}));
  await createApiClient(fetcher).call('get_me',{});
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it('cancels the delay after a network error',async()=>{
  vi.useFakeTimers();
  const controller=new AbortController();
  const fetcher=vi.fn().mockRejectedValue(new TypeError('network'));
  const result=createApiClient(fetcher).call('get_me',{signal:controller.signal});
  await vi.advanceTimersByTimeAsync(10);
  controller.abort();
  expect(await result).toMatchObject({ok:false,error:{code:'CANCELLED'}});
  expect(fetcher).toHaveBeenCalledTimes(1);
});

it('recovers a GET from a network interruption without changing request options',async()=>{
  vi.useFakeTimers();
  const fetcher=vi.fn().mockRejectedValueOnce(new TypeError('network')).mockResolvedValueOnce(Response.json({
    meta:{version:'http-v1',request_id:'12345678-1234-4234-8234-123456789abc'},
    data:{id:1,username:'synthetic',selected_grade_id:null,onboarding_mode:null,onboarding_complete:false},
  }));
  const request=createApiClient(fetcher).call('get_me',{});
  await vi.advanceTimersByTimeAsync(500);
  expect((await request).ok).toBe(true);
  expect(fetcher).toHaveBeenCalledTimes(2);
  expect(fetcher.mock.calls[1]).toEqual(fetcher.mock.calls[0]);
});

it('allows time for cold publication validation only on publication reads',async()=>{
  const timeout=vi.spyOn(AbortSignal,'timeout');
  try {
    for(const path of ['progress/account/summary','adaptive','topics/slug/exercises','notes','practice/id/submitted','users/me']){
      await safeRead('/api/v1/'+path+'/',{},async()=>new Response(null));
      expect(timeout).toHaveBeenLastCalledWith(path==='users/me'?15000:30000);
    }
  } finally { timeout.mockRestore(); }
});
