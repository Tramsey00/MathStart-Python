import {useEffect, useState} from 'react';
import {IdentityIcon} from '../identity/identity-icon';
import {useSession} from '../identity/session';
import {confirmRemoval, NoteConflict, useNotes, writeNote} from './notes';
import './lesson-bookmark.css';

const add = 'Добавить в заметки';
const icon = <><IdentityIcon name="bookmark"/><span>Заметка</span></>;

export function LessonBookmark({slug,path}:{slug:string; path:string}) {
  const {user,status,refresh} = useSession();
  if (status === 'checking') return <span className="lesson-bookmark" aria-busy="true">{icon}</span>;
  if (status === 'error') return <button type="button" className="lesson-bookmark" onClick={() => void refresh()}
    title="Повторить проверку входа" aria-label="Повторить проверку входа"><IdentityIcon name="bookmark"/><span>Повторить</span></button>;
  if (!user) {
    const href = '/auth?mode=login&return=';
    return <a className="lesson-bookmark" title={add} aria-label="Войти, чтобы добавить в заметки"
      href={href+encodeURIComponent(path)} onClick={event => {
        event.currentTarget.href = href+encodeURIComponent(path+location.search+location.hash);
      }}>{icon}</a>;
  }
  return <TopicBookmark key={user.id+':'+slug} owner={String(user.id)} slug={slug}/>;
}

function TopicBookmark({owner,slug}:{owner:string; slug:string}) {
  const {notes,setNotes,failed,reload} = useNotes(owner,slug);
  const note = notes?.[0];
  const [saving,setSaving] = useState(false);
  const [message,setMessage] = useState('');
  const [error,setError] = useState('');
  useEffect(() => {
    if (!message) return;
    const timer = setTimeout(() => setMessage(''), 2400);
    return () => clearTimeout(timer);
  },[message]);

  async function toggle() {
    if (!notes || saving || (note && !confirmRemoval(note))) return;
    setSaving(true);
    setMessage('');
    setError('');
    try {
      const updated = await writeNote(owner,slug,note ? {method:'DELETE',comment:note.comment} : {method:'PUT'});
      setNotes(updated ? [updated] : []);
      setMessage(updated ? 'Добавлено в заметки' : 'Убрано из заметок');
    } catch (reason) {
      setError(reason instanceof NoteConflict ? 'Комментарий изменился.' : 'Не удалось подтвердить изменение.');
    } finally {
      setSaving(false);
    }
  }

  const label = !notes ? 'Загружаем заметку' : note ? 'Убрать из заметок' : add;
  return <div className="lesson-bookmark-wrap">
    <button className="lesson-bookmark" type="button" title={label} aria-label={label}
      aria-pressed={notes ? !!note : undefined} disabled={!notes || saving || !!error} onClick={toggle}>
      {icon}
    </button>
    {message && <span role="status">{message}</span>}
    {(failed || error) && <span role="alert">{error || 'Заметка недоступна.'}{' '}
      <button type="button" onClick={() => {setError(''); reload();}}>{failed ? 'Повторить' : 'Проверить'}</button>
    </span>}
  </div>;
}
