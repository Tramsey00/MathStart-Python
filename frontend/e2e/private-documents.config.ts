import {defineConfig} from '@playwright/test';

export default defineConfig({
  testDir:'.', testMatch:'private-documents.spec.ts', workers:1, retries:0,
  timeout:30_000, reporter:'list', outputDir:'../.cache/private-documents-results',
  use:{baseURL:'http://127.0.0.1:18741', browserName:'chromium', channel:'chrome',
    trace:'off', screenshot:'off'},
  projects:[
    {name:'desktop',use:{viewport:{width:1440,height:1000}}},
    {name:'mobile',use:{viewport:{width:390,height:844}}},
  ],
});
