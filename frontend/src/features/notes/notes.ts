import {useEffect, useState} from 'react';
import {parseJson} from '../../shared/api/json-boundary';
import {safeRead} from '../../shared/api/safe-read';
import {api} from '../identity/session';

export type Note = {
  slug:string; url:string; title:string; grade:number; subject:string; created_at:string; comment:string;
};

const root = '/api/v1/notes/';
const options = {credentials:'same-origin', cache:'no-store', redirect:'error'} as const;
const object = (v:unknown): v is Record<string,unknown> => !!v && typeof v === 'object' && !Array.isArray(v);

function isNote(v:unknown): v is Note {
  return object(v) && typeof v.slug === 'string' && /^[a-z0-9-]+$/.test(v.slug)
    && typeof v.url === 'string' && /^\/materials\/(?:[5-9]|10)-[a-z]+-\d+$/.test(v.url)
    && typeof v.title === 'string' && typeof v.subject === 'string'
    && typeof v.grade === 'number' && Number.isInteger(v.grade) && v.grade >= 5 && v.grade <= 10
    && typeof v.created_at === 'string' && Number.isFinite(Date.parse(v.created_at))
    && typeof v.comment === 'string' && Array.from(v.comment).length <= 1000;
}

async function unpack(response:Response) {
  if (response.status !== 200 || !/^application\/json(?:;|$)/i.test(response.headers.get('Content-Type') ?? '')) {
    throw new Error('Notes request failed');
  }
  const envelope = parseJson(await response.text());
  if (!object(envelope) || !object(envelope.meta) || envelope.meta.version !== 'http-v1'
      || typeof envelope.meta.request_id !== 'string') throw new Error('Invalid notes envelope');
  return envelope.data;
}

export async function readNotes(owner:string, signal:AbortSignal, slug?:string) {
  const data = await unpack(await safeRead(slug ? root + encodeURIComponent(slug) + '/' : root, {
    ...options, signal, method:'GET', headers:{'X-Notes-Owner':owner},
  }));
  if (slug) {
    if (data === null) return [];
    if (isNote(data) && data.slug === slug) return [data];
  } else if (Array.isArray(data) && data.every(isNote)) {
    return data.sort((a,b) => Date.parse(b.created_at) - Date.parse(a.created_at));
  }
  throw new Error('Invalid notes response');
}

// Both consumers are keyed by owner and, on lesson pages, by topic.
export function useNotes(owner:string, slug?:string) {
  const [notes,setNotes] = useState<Note[]>();
  const [failed,setFailed] = useState(false);
  const [attempt,setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    const {signal} = controller;
    setNotes(undefined);
    setFailed(false);
    void readNotes(owner, signal, slug).then(
      result => { if (!signal.aborted) setNotes(result); },
      () => { if (!signal.aborted) setFailed(true); },
    );
    return () => controller.abort();
  },[owner,slug,attempt]);
  return {notes,setNotes,failed,reload:() => setAttempt(n => n + 1)};
}

export function confirmRemoval(note:Note) {
  return !note.comment || window.confirm('Удалить заметку вместе с личным комментарием?');
}

export class NoteConflict extends Error {}

export async function writeNote(owner:string, slug:string, change:
  {method:'PUT'} | {method:'PATCH'|'DELETE'; comment:string}) {
  const signal = AbortSignal.timeout(15_000);
  const csrf = await api.call('get_csrf',{signal});
  if (!csrf.ok) throw new Error('CSRF unavailable');
  const response = await fetch(root + encodeURIComponent(slug) + '/', {
    ...options, method:change.method, signal,
    headers:{'Content-Type':'application/json','X-CSRFToken':csrf.value.data.csrf_token,'X-Notes-Owner':owner},
    body:JSON.stringify(change.method === 'PUT' ? {} : {comment:change.comment}),
  });
  if (response.status === 409 && change.method === 'DELETE') throw new NoteConflict();
  const data = await unpack(response);
  if (change.method === 'DELETE' && data === null) return null;
  if (change.method !== 'DELETE' && isNote(data) && data.slug === slug) return data;
  throw new Error('Invalid note response');
}
