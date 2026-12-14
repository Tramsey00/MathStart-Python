import { useEffect, useImperativeHandle, useRef, useState, type Ref } from 'react';
import { Schema, type Node as DocumentNode } from 'prosemirror-model';
import { TextSelection, EditorState, Plugin } from 'prosemirror-state';
import { EditorView, type NodeView } from 'prosemirror-view';
import { history, undo, redo } from 'prosemirror-history';
import { keymap } from 'prosemirror-keymap';
import { baseKeymap } from 'prosemirror-commands';
import type { MathfieldElement } from 'mathlive';
import 'mathlive/fonts.css';
import { Button } from '../../shared/ui/components';

type Run = {type: 'text'; text: string} | {type: 'math'; latex: string};
export type SolutionDocument = {version: 1; paragraphs: {runs: Run[]}[]};
export type SolutionEditorHandle = {readSnapshot: () => SolutionDocument | null};

const schema = new Schema({
  nodes: {
    doc: {content: 'paragraph+'},
    paragraph: {group: 'block', content: 'inline*', toDOM: () => ['p', 0], parseDOM: [{tag: 'p'}]},
    text: {group: 'inline'},
    math: {
      group: 'inline', inline: true, atom: true, attrs: {latex: {}},
      toDOM: node => ['span', {'data-practice-math': node.attrs.latex}, node.attrs.latex],
      parseDOM: [{tag: 'span[data-practice-math]', getAttrs: element => ({
        latex: element.getAttribute('data-practice-math') ?? '',
      })}],
    },
  },
});

function decode(document: SolutionDocument) {
  return schema.node('doc', null, document.paragraphs.length ? document.paragraphs.map(({runs}) =>
    schema.node('paragraph', null, runs.flatMap(run => run.type === 'math'
      ? [schema.node('math', {latex: run.latex})] : run.text ? [schema.text(run.text)] : []))) : [schema.node('paragraph')]);
}

function encode(node: DocumentNode, readMath?: (position: number) => string | undefined): SolutionDocument {
  const paragraphs: SolutionDocument['paragraphs'] = [];
  node.forEach((paragraph, offset) => {
    const runs: Run[] = [];
    paragraph.forEach((part, partOffset) => {
      if (part.type === schema.nodes.math) {
        runs.push({type: 'math', latex: readMath?.(offset + partOffset + 1) ?? part.attrs.latex});
      }
      else if (part.text) runs.push({type: 'text', text: part.text});
    });
    paragraphs.push({runs});
  });
  return {version: 1, paragraphs};
}

function usable(document: SolutionDocument) {
  return document.paragraphs.length <= 40
    && document.paragraphs.every(({runs}) => runs.length <= 60 && runs.every(run =>
      run.type === 'math' ? run.latex.length <= 512 : run.text.length <= 2048))
    && new TextEncoder().encode(JSON.stringify(document)).length < 48_000;
}

function focusMath(view: EditorView, position: number, atEnd = true) {
  const field = (view.nodeDOM(position) as HTMLElement | null)?.querySelector<MathfieldElement>('math-field');
  if (!field) return;
  field.focus();
  field.executeCommand(atEnd ? 'moveToMathfieldEnd' : 'moveToMathfieldStart');
}

function mathNode(constructor: typeof MathfieldElement, writable: () => boolean) {
  return (initial: DocumentNode, view: EditorView, getPos: () => number | undefined): NodeView => {
    const dom = document.createElement('span');
    dom.className = 'practice-inline-math';
    dom.contentEditable = 'false';
    const field = new constructor();
    field.setAttribute('aria-label', 'Формула');
    field.mathVirtualKeyboardPolicy = 'manual';
    field.readOnly = !writable();
    let node = initial;
    field.value = node.attrs.latex;
    dom.append(field);
    field.addEventListener('input', () => {
      const pos = getPos();
      if (pos === undefined || !writable()) return;
      const latex = field.value;
      if (latex === node.attrs.latex) return;
      if (latex.length > 512) {
        field.setValue(node.attrs.latex, {silenceNotifications: true});
        return;
      }
      view.dispatch(view.state.tr.setNodeMarkup(pos, undefined, {latex}));
    });
    field.addEventListener('move-out', event => {
      const pos = getPos();
      if (pos === undefined) return;
      const direction = (event as CustomEvent<{direction: string}>).detail?.direction;
      if (direction !== 'forward' && direction !== 'backward') return;
      event.preventDefault();
      view.dispatch(view.state.tr.setSelection(TextSelection.create(view.state.doc,
        pos + (direction === 'forward' ? node.nodeSize : 0))));
      view.focus();
    });
    field.addEventListener('keydown', event => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      const key = event.key.toLowerCase();
      if (key !== 'z' && key !== 'y') return;
      event.preventDefault();
      event.stopImmediatePropagation();
      (key === 'y' || event.shiftKey ? redo : undo)(view.state, view.dispatch);
    }, {capture: true});
    return {
      dom,
      ignoreMutation: () => true,
      stopEvent: () => true,
      update(next) {
        if (next.type !== node.type) return false;
        node = next;
        if (field.value !== next.attrs.latex) field.setValue(next.attrs.latex, {silenceNotifications: true});
        return true;
      },
    };
  };
}

function shortcuts() {
  return new Plugin({
    props: {
      handleTextInput(view, from, to, text) {
        if (view.composing || from !== to || !/^[0-9]$/.test(text)) return false;
        const start = view.state.doc.resolve(from);
        const previous = start.parent.textBetween(0, start.parentOffset);
        const match = /([a-zA-Z0-9]+)\^$/.exec(previous);
        if (!match) return false;
        const pos = from - match[0].length;
        view.dispatch(view.state.tr.replaceWith(pos, to, schema.node('math', {latex: match[1] + '^{' + text + '}'})));
        focusMath(view, pos);
        return true;
      },
      handleKeyDown(view, event) {
        if (!view.composing && event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
          const template = insertions.find(item => item.key === event.code);
          if (template && view.editable) {
            insertFormula(view, template.latex);
            return true;
          }
        }
        const selection = view.state.selection;
        if (view.composing || !selection.empty || event.shiftKey || event.ctrlKey || event.metaKey || event.altKey) return false;
        const before = event.key === 'ArrowLeft';
        if (!before && event.key !== 'ArrowRight') return false;
        const cursor = selection.$head;
        const next = before ? cursor.nodeBefore : cursor.nodeAfter;
        if (next?.type !== schema.nodes.math) return false;
        focusMath(view, cursor.pos - (before ? next.nodeSize : 0), before);
        return true;
      },
      clipboardTextSerializer: slice => {
        const lines: string[] = [];
        slice.content.forEach(node => {
          lines.push(node.type === schema.nodes.math ? node.attrs.latex :
            node.textBetween(0, node.content.size, '', part => part.type === schema.nodes.math ? part.attrs.latex : ''));
        });
        return lines.join('\n');
      },
    },
  });
}

const insertions = [
  {label: 'Степень', symbol: 'x²', key: 'Digit6', shortcut: 'Alt+6',
    latex: String.raw`\placeholder{}^{\placeholder{}}`},
  {label: 'Дробь', symbol: '½', key: 'Slash', shortcut: 'Alt+/',
    latex: String.raw`\frac{\placeholder{}}{\placeholder{}}`},
  {label: 'Корень', symbol: '√', key: 'KeyR', shortcut: 'Alt+R',
    latex: String.raw`\sqrt{\placeholder{}}`},
];

function insertFormula(view: EditorView, latex: string) {
  const active = view.dom.querySelector<MathfieldElement>('math-field:focus-within');
  if (active) {
    active.insert(latex, {format: 'latex', selectionMode: 'placeholder'});
    active.focus();
    return;
  }
  const {from, to} = view.state.selection;
  const node = schema.node('math', {latex});
  const transaction = view.state.tr.replaceRangeWith(from, to, node);
  const position = transaction.mapping.map(from, -1);
  view.dispatch(transaction);
  const field = (view.nodeDOM(position) as HTMLElement | null)?.querySelector<MathfieldElement>('math-field');
  if (field) {
    field.focus();
    field.executeCommand('moveToMathfieldStart');
    field.executeCommand('moveToNextPlaceholder');
  }
}

export function SolutionEditor({document: value, readOnly, genericPower, describedBy, onChange, ref}: {
  document: SolutionDocument; readOnly: boolean; genericPower: boolean; describedBy?: string; onChange: (value: SolutionDocument) => void;
  ref: Ref<SolutionEditorHandle>;
}) {
  const host = useRef<HTMLDivElement>(null);
  const editor = useRef<EditorView | null>(null);
  const callback = useRef(onChange);
  const pending = useRef(value);
  const writable = useRef(!readOnly);
  const [error, setError] = useState('');
  const [loaded, setLoaded] = useState(false);
  callback.current = onChange;
  pending.current = value;
  writable.current = !readOnly;

  useImperativeHandle(ref, () => ({
    readSnapshot() {
      const view = editor.current;
      if (!view) return null;
      // ProseMirror can still have native input queued in its DOM observer.
      const live = view as EditorView & {domObserver: {forceFlush(always: boolean): void}};
      live.domObserver.forceFlush(true);
      const snapshot = encode(view.state.doc, position =>
        (view.nodeDOM(position) as HTMLElement | null)?.querySelector<MathfieldElement>('math-field')?.value);
      if (usable(snapshot)) return snapshot;
      setError('Сократи решение, чтобы продолжить.');
      return null;
    },
  }), []);

  useEffect(() => {
    let disposed = false;
    let view: EditorView | undefined;
    void import('mathlive').then(({ MathfieldElement }) => {
      if (disposed || !host.current) return;
      MathfieldElement.fontsDirectory = null;
      MathfieldElement.soundsDirectory = null;
      view = new EditorView(host.current, {
        state: EditorState.create({doc: decode(pending.current), plugins: [
          shortcuts(), history(), keymap({'Mod-z': undo, 'Mod-Shift-z': redo, 'Mod-y': redo}), keymap(baseKeymap),
        ]}),
        attributes: { role: 'textbox', 'aria-label': 'Решение', 'aria-multiline': 'true', spellcheck: 'true' },
        editable: () => writable.current,
        nodeViews: {math: mathNode(MathfieldElement, () => writable.current)},
        dispatchTransaction(this: EditorView, transaction) {
          const next = this.state.apply(transaction);
          if (transaction.docChanged) {
            const document = encode(next.doc);
            if (!usable(document)) {
              setError('Сократи решение, чтобы продолжить.');
              return;
            }
            setError('');
            this.updateState(next);
            callback.current(document);
          } else this.updateState(next);
        },
      });
      editor.current = view;
      setLoaded(true);
    }).catch(() => { if (!disposed) setError('Не удалось открыть редактор решения.'); });
    return () => { disposed = true; view?.destroy(); editor.current = null; };
  }, []);

  useEffect(() => {
    const view = editor.current;
    if (!view) return;
    if (describedBy) view.dom.setAttribute('aria-describedby', describedBy);
    else view.dom.removeAttribute('aria-describedby');
    view.setProps({editable: () => writable.current});
    view.dom.querySelectorAll<MathfieldElement>('math-field').forEach(field => { field.readOnly = readOnly; });
    const next = decode(value);
    if (!next.eq(view.state.doc) && !view.composing) {
      view.updateState(view.state.apply(view.state.tr.replaceWith(
        0, view.state.doc.content.size, next.content).setMeta('addToHistory', false)));
    }
  }, [readOnly, value, loaded, describedBy]);

  return <div className="practice-field">
    <span className="practice-solution-title">Решение</span>
    <div className="practice-solution">
      <div className="practice-solution-document" ref={host}/>
      <div className="practice-symbols" role="group" aria-label="Математические символы">
        {insertions.map(item => <Button key={item.label} aria-label={item.label} disabled={!loaded || readOnly}
          aria-keyshortcuts={item.shortcut} title={item.label + ' · ' + item.shortcut}
          onMouseDown={event => event.preventDefault()} onClick={() => {
            if (editor.current && !readOnly) insertFormula(editor.current, item.latex);
          }}>{genericPower && item.key === 'Digit6' ? <span aria-hidden="true">a<sup>n</sup></span> : item.symbol}</Button>)}
      </div>
    </div>
    {error && <p role="status">{error}</p>}
  </div>;
}
