import {test, expect, type Page} from '@playwright/test';
import {randomUUID} from 'node:crypto';

// Run only against an explicitly supplied, operator-owned rehearsal stack.
// Credentials are synthetic and memory-only. Do not retain traces or cookies.
test.use({trace:'off',screenshot:'off'});

function mutation(page:Page, method:string, path:string) {
  return page.waitForResponse(r=>r.request().method()===method && new URL(r.url()).pathname===path);
}

test('production notes: acknowledge writes before reload, cancel, clear and delete', async({page})=>{
  const topicPath=process.env.MATHSTART_NOTES_TOPIC_PATH;
  const slug=process.env.MATHSTART_NOTES_TOPIC_SLUG;
  if(!process.env.MATHSTART_E2E_BASE_URL || !topicPath || !slug) {
    throw Error('Explicit owned stack URL, public topic path and slug are required');
  }
  const username='notes_'+randomUUID().slice(0,12);
  const password=randomUUID()+'!aA9';
  await page.goto('/auth?mode=register');
  await page.locator('[name=username]').fill(username);
  await page.locator('[name=password]').fill(password);
  const registered=mutation(page,'POST','/api/v1/auth/register/');
  await page.getByRole('button',{name:'Создать аккаунт',exact:true}).click();
  expect((await registered).status()).toBe(201);
  await page.waitForURL(/\/account\//);

  await page.goto(topicPath);
  const notePath='/api/v1/notes/'+slug+'/';
  const created=mutation(page,'PUT',notePath);
  await page.getByRole('button',{name:'Добавить в заметки',exact:true}).click();
  expect((await created).status()).toBe(200);
  await expect(page.getByRole('button',{name:'Убрать из заметок',exact:true})).toBeVisible();
  await page.goto('/account/?section=notes');
  const row=page.locator('.note-entry').filter({has:page.locator('a[href="'+topicPath+'"]')});
  await expect(row).toHaveCount(1);
  let documentRequests=0;
  page.on('request',r=>{if(r.isNavigationRequest() && r.frame()===page.mainFrame())documentRequests++;});
  const navigationsBefore=documentRequests;

  for(const comment of ['Created in real browser','Edited in real browser']) {
    await row.getByRole('button',{name:comment.startsWith('Created')?'Добавить комментарий':'Изменить комментарий',exact:true}).click();
    await row.getByRole('textbox',{name:'Личный комментарий'}).fill(comment);
    // Visible text may still belong to TEXTAREA. It is not a saved-state assertion.
    const saved=mutation(page,'PATCH',notePath);
    await row.getByRole('button',{name:'Сохранить',exact:true}).click();
    const response=await saved;
    expect(response.status()).toBe(200);
    expect((await response.json()).data.comment).toBe(comment);
    await expect(row.locator('.note-comment')).toHaveText(comment);
    await expect(row.getByRole('textbox')).toHaveCount(0);
    expect(documentRequests).toBe(navigationsBefore);
  }
  await page.reload();
  await expect(row.locator('.note-comment')).toHaveText('Edited in real browser');
  let patches=0;
  page.on('request',r=>{if(r.method()==='PATCH' && new URL(r.url()).pathname===notePath)patches++;});
  await row.getByRole('button',{name:'Изменить комментарий',exact:true}).click();
  await row.getByRole('textbox',{name:'Личный комментарий'}).fill('Discarded draft');
  await row.getByRole('button',{name:'Отмена',exact:true}).click();
  await expect(row.getByRole('textbox')).toHaveCount(0);
  await expect(row.locator('.note-comment')).toHaveText('Edited in real browser');
  expect(patches).toBe(0);
  await page.reload();
  await expect(row.locator('.note-comment')).toHaveText('Edited in real browser');

  await row.getByRole('button',{name:'Изменить комментарий',exact:true}).click();
  const cleared=mutation(page,'PATCH',notePath);
  await row.getByRole('button',{name:'Удалить комментарий',exact:true}).click();
  const clearResponse=await cleared;
  expect(clearResponse.status()).toBe(200);
  expect((await clearResponse.json()).data.comment).toBe('');
  await expect(row.locator('.note-comment')).toHaveCount(0);
  await page.reload();
  await expect(row.getByRole('button',{name:'Добавить комментарий',exact:true})).toBeVisible();
  const deleted=mutation(page,'DELETE',notePath);
  await row.getByRole('button',{name:'Удалить заметку',exact:true}).click();
  expect((await deleted).status()).toBe(200);
  await expect(row).toHaveCount(0);
  await page.reload();
  await expect(page.locator('.note-entry')).toHaveCount(0);
});

test('other account forms acknowledge mutations before navigation', async({page})=>{
  if(!process.env.MATHSTART_E2E_BASE_URL)throw Error('Explicit owned stack URL required');
  const username='forms_'+randomUUID().slice(0,12);
  const password=randomUUID()+'!aA9';
  const replacement=randomUUID()+'!bB8';
  await page.goto('/auth?mode=register');
  await page.locator('[name=username]').fill(username);
  await page.locator('[name=password]').fill(password);
  const registered=mutation(page,'POST','/api/v1/auth/register/');
  await page.getByRole('button',{name:'Создать аккаунт',exact:true}).click();
  expect((await registered).status()).toBe(201);
  await page.waitForURL(/\/account\//);
  let documents=0;
  page.on('request',r=>{if(r.isNavigationRequest() && r.frame()===page.mainFrame())documents++;});
  await page.locator('.orbit-grade input[type=radio]').first().check();
  const saved=mutation(page,'PATCH','/api/v1/users/me/');
  await page.getByRole('button',{name:'Сохранить класс',exact:true}).click();
  expect((await saved).status()).toBe(200);
  await expect(page.getByText('Класс сохранён',{exact:true})).toBeVisible();
  expect(documents).toBe(0);

  await page.getByRole('button',{name:'Безопасность',exact:true}).click();
  const form=page.locator('.password-change-form');
  await form.locator('[name=current_password]').fill(password);
  await form.locator('[name=new_password]').fill(replacement);
  await form.locator('[name=confirm_password]').fill(replacement);
  const changed=mutation(page,'POST','/api/v1/account/password/');
  await form.getByRole('button',{name:'Сменить пароль',exact:true}).click();
  expect((await changed).status()).toBe(200);
  expect(documents).toBe(0);

  await page.goto('/auth?mode=login');
  await page.locator('[name=username]').fill(username);
  await page.locator('[name=password]').fill(replacement);
  const loggedIn=mutation(page,'POST','/api/v1/auth/login/');
  await page.getByRole('button',{name:'Войти',exact:true}).click();
  expect((await loggedIn).status()).toBe(200);
  await page.waitForURL(/\/account\//);
  const loggedOut=mutation(page,'POST','/api/v1/auth/logout/');
  await page.getByRole('button',{name:'Выйти',exact:true}).click();
  expect((await loggedOut).status()).toBe(200);
  await page.goto('/auth?mode=recover');
  await page.locator('[name=username]').fill(username);
  const before=documents;
  const recovery=mutation(page,'POST','/api/v1/account/recover/');
  await page.getByRole('button',{name:'Получить ссылку',exact:true}).click();
  expect((await recovery).status()).toBe(503);
  await expect(page.getByText('Почтовая отправка сейчас недоступна.',{exact:false})).toBeVisible();
  expect(documents).toBe(before);
});
