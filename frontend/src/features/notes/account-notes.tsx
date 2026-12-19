import {useId, useState} from 'react';
import {Link} from 'react-router';
import {IdentityIcon} from '../identity/identity-icon';
import {confirmRemoval, NoteConflict, readNotes, useNotes, writeNote, type Note} from './notes';
import '../identity/grade-dashboard.css';
import './account-notes.css';

const date = new Intl.DateTimeFormat('ru-RU',{year:'numeric',month:'short',day:'numeric'});

export function AccountNotes({owner}:{owner:string}) {
  return <NoteList key={owner} owner={owner}/>;
}

function NoteList({owner}:{owner:string}) {
  const {notes,setNotes,failed,reload} = useNotes(owner);
  const [grade,setGrade] = useState(0);
  const empty = notes && !notes.some(note => !grade || grade === note.grade);
  return <section className="account-pane account-notes" aria-label="Сохранённые темы">
    <div className="skill-filters" role="group" aria-label="Класс">
      {[0,5,6,7,8,9,10].map(value => <button key={value} type="button" aria-pressed={value === grade}
        onClick={() => setGrade(value)}>{value ? value+' класс' : 'Все классы'}</button>)}
    </div>
    {failed ? <div role="alert">Не удалось загрузить заметки.{' '}
      <button className="identity-secondary" onClick={reload}>Повторить</button>
    </div> : !notes ? <p role="status">Загружаем заметки…</p> : <>
      {empty && <div className="notes-empty">
        <IdentityIcon name="bookmark"/>
        <h3>{grade ? 'За '+grade+' класс заметок пока нет' : 'Заметок пока нет'}</h3>
        <p>Нажмите на закладку рядом с названием темы, чтобы вернуться к ней позже.</p>
        <Link className="identity-button" to={grade ? '/materials?grade='+grade+'-klass' : '/materials'}>
          К материалам
        </Link>
      </div>}
      <ol className="notes-list" hidden={empty}>
        {notes.map(note => <li key={note.slug} hidden={!!grade && grade !== note.grade}>
          <NoteRow note={note} owner={owner} onUpdate={updated => setNotes(current =>
            current?.flatMap(item => item.slug !== note.slug ? [item] : updated ? [updated] : []))}/>
        </li>)}
      </ol>
    </>}
  </section>;
}

function NoteRow({owner,note,onUpdate}:{owner:string; note:Note; onUpdate:(note:Note|null) => void}) {
  const [draft,setDraft] = useState<string|null>(null);
  const [busy,setBusy] = useState(false);
  const [error,setError] = useState('');
  const countId = useId();
  const length = Array.from(draft ?? '').length;
  function edit(value:string|null) {
    setError('');
    setDraft(value);
  }
  async function save(comment:string|null) {
    if (busy || (comment === null && !confirmRemoval(note))) return;
    setBusy(true);
    setError('');
    try {
      const updated = await writeNote(owner,note.slug,comment === null
        ? {method:'DELETE',comment:note.comment} : {method:'PATCH',comment});
      onUpdate(updated);
      setDraft(null);
    } catch (reason) {
      if (reason instanceof NoteConflict) {
        setError('Заметка изменилась в другой вкладке. Удаление отменено.');
        try {
          const [current] = await readNotes(owner,AbortSignal.timeout(15_000),note.slug);
          onUpdate(current ?? null);
        } catch {
          setError('Заметка изменилась. Откройте раздел заново перед удалением.');
        }
      } else {
        setError('Не удалось подтвердить изменение. Проверьте соединение и попробуйте ещё раз.');
      }
    } finally {
      setBusy(false);
    }
  }

  return <>
    <div className="note-meta">
      <span>{note.grade} класс · {note.subject}</span>
      <time dateTime={note.created_at}>{date.format(new Date(note.created_at))}</time>
    </div>
    <h3><Link to={note.url}>{note.title}</Link></h3>
    {draft === null ? <>
      {note.comment && <p className="note-comment">{note.comment}</p>}
      <div className="note-actions">
        <button type="button" disabled={busy} onClick={() => edit(note.comment)}>
          {note.comment ? 'Изменить комментарий' : 'Добавить комментарий'}
        </button>
        <button type="button" disabled={busy} onClick={() => void save(null)}>Удалить заметку</button>
      </div>
    </> : <form onSubmit={event => {event.preventDefault(); void save(draft);}}>
      <textarea autoFocus aria-label="Личный комментарий" aria-describedby={countId} disabled={busy}
        rows={3} value={draft} aria-invalid={length > 1000}
        onChange={event => setDraft(event.target.value)} />
      <small id={countId}>{length > 1000 && 'Сократите комментарий. '}{length} / 1000</small>
      <div className="note-actions">
        <button type="submit" className="identity-button" disabled={busy || length > 1000 || draft === note.comment}>
          {busy ? 'Сохраняем…' : 'Сохранить'}
        </button>
        <button type="button" disabled={busy} onClick={() => edit(null)}>Отмена</button>
        {note.comment && <button type="button" disabled={busy} onClick={() => void save('')}>
          Удалить комментарий
        </button>}
      </div>
    </form>}
    {error && <p role="alert">{error}</p>}
  </>;
}
