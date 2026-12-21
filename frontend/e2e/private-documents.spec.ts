import {test, expect, type Page} from '@playwright/test';
import {readFileSync} from 'node:fs';
import {resolve, sep} from 'node:path';

// Actual production artifacts; API responses are synthetic and browser-local.
// No server, database, migrations, production requests or persisted credentials.
const directory = process.env.MATHSTART_SITE_DIR;
if (!directory || !process.env.MATHSTART_INPUT_INDEX) throw Error('Explicit MATHSTART_SITE_DIR and MATHSTART_INPUT_INDEX required');
const root = resolve(directory);
const manifest = JSON.parse(readFileSync(resolve(root,'output-manifest.json'),'utf8'));
const index = JSON.parse(readFileSync(resolve(process.env.MATHSTART_INPUT_INDEX!), 'utf8'));
const topic = index.pages.find((p:{canonical_path:string})=>p.canonical_path==='/materials/5-math-1');
if(!topic) throw Error('The local public handoff must include /materials/5-math-1');
const note = {slug:topic.slug,url:topic.canonical_path,title:'Сохранённая тема',grade:5,
  subject:'Математика',created_at:'2026-12-20T12:00:00Z',comment:'Synthetic local note'};
const meta = {version:'http-v1',request_id:'00000000-0000-4000-8000-000000000001'};
const types:Record<string,string> = {js:'text/javascript',css:'text/css',html:'text/html',
  svg:'image/svg+xml',json:'application/json',ttf:'font/ttf',woff2:'font/woff2'};

async function localArtifact(page:Page, authenticated:boolean, hasNote=true) {
  await page.route('**/*',async route=>{
    const url = new URL(route.request().url());
    if(url.origin !== 'http://127.0.0.1:18741') return route.abort();
    if(url.pathname.startsWith('/api/')) {
      let data:unknown;
      if(url.pathname==='/api/v1/users/me/' && authenticated) data = {
        id:1,username:'local_fixture',selected_grade_id:null,onboarding_mode:null,onboarding_complete:true,
      };
      else if(url.pathname==='/api/v1/notes/') data = hasNote ? [note] : [];
      else if(url.pathname==='/api/v1/notes/'+note.slug+'/') data = note;
      else if(url.pathname==='/api/v1/grades/') return route.fulfill({json:{data:[],meta:{...meta,
        pagination:{next_cursor:null,has_more:false,page_size:20}}}});
      else return route.fulfill({status:authenticated?503:401,json:{error:{
        code:authenticated?'SERVICE_UNAVAILABLE':'AUTHENTICATION_REQUIRED',request_id:meta.request_id,
        retryable:false,field_errors:{},
      }}});
      return route.fulfill({json:{data,meta}});
    }
    let file:string|undefined;
    if(url.pathname==='/auth' || url.pathname==='/account/') file='_private/shell.html';
    else file=manifest.files.find((f:{url:string;path:string})=>f.url===url.pathname
      || '/'+f.path===url.pathname)?.path;
    // Frozen public documents have no live React Router .data server.
    if(!file) return route.fulfill({status:404,contentType:'text/html',body:'Not found'});
    if(resolve(root,file).startsWith(root+sep)) {
      return route.fulfill({body:readFileSync(resolve(root,file)),contentType:route.request().isNavigationRequest()
        ? 'text/html' : types[file.split('.').at(-1)!]||'application/octet-stream'});
    }
    throw Error('Artifact path outside local root');
  });
}

test('auth owns its document without a legacy header or footer after hydration',async({page})=>{
  await localArtifact(page,false);
  await page.goto('/auth?mode=login');
  await expect(page.getByRole('heading',{name:'С возвращением'})).toBeVisible();
  await expect(page.locator('.ms-site-header,.ms-site-footer')).toHaveCount(0);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.getByRole('link',{name:'Регистрация',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Создать аккаунт'})).toBeVisible();
  await expect(page.locator('.ms-site-header,.ms-site-footer')).toHaveCount(0);
});

test('account owns one shell after private document hydration',async({page})=>{
  await localArtifact(page,true);
  await page.goto('/account/?section=notes');
  await expect(page.getByRole('link',{name:note.title,exact:true})).toBeVisible();
  await expect(page.locator('.ms-site-header,.ms-site-footer')).toHaveCount(0);
  await expect(page.getByRole('navigation',{name:'Основная навигация'})).toHaveCount(1);
  expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('a note opens the published lesson document without a client-router 404',async({page})=>{
  await localArtifact(page,true);
  await page.goto('/account/?section=notes');
  const link=page.getByRole('link',{name:note.title,exact:true});
  await expect(link).toBeVisible();
  let documents=0;
  page.on('request',request=>{
    if(request.isNavigationRequest() && request.frame()===page.mainFrame()) documents++;
  });
  await link.click();
  await expect(page).toHaveURL('http://127.0.0.1:18741'+note.url);
  await expect(page.locator('.lesson-page h1')).toBeVisible();
  expect(documents).toBe(1);
  await expect(page.getByRole('heading',{name:'Страница не найдена',exact:true})).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.lesson-page h1')).toBeVisible();
  await expect(page.locator('.ms-site-header,.ms-site-footer')).toHaveCount(0);
});

test('empty notes open the published catalogue document',async({page})=>{
  await localArtifact(page,true,false);
  await page.goto('/account/?section=notes');
  const link=page.getByRole('link',{name:'К материалам',exact:true});
  await expect(link).toBeVisible();
  let documents=0;
  page.on('request',request=>{
    if(request.isNavigationRequest() && request.frame()===page.mainFrame()) documents++;
  });
  await link.click();
  await expect(page).toHaveURL('http://127.0.0.1:18741/materials');
  await expect(page.locator('.catalogue-page #learning')).toBeVisible();
  expect(documents).toBe(1);
});
