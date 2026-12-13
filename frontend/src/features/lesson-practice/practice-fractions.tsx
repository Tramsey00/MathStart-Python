import { Fragment, type ReactNode } from 'react';
import { fractionNode, mathExpression, mathToken, powerNode, rootNode } from '../../shared/lesson/math-notation.mjs';
import { LessonSource } from '../../shared/lesson/source-renderer';

// Only the operand forms used by the edition. In a spaced product quotient
// the entire product belongs above the bar, unlike a coefficient times a fraction.
const group = /\((?=[^()]*[\daxn])[\daxn√∛²±+−· \t-]+\)/u.source;
const atom = String.raw`(?:⁴?√(?:${group}|\d+)|∛\d+|${group}²?|\d+|[abnx]²?)`;
const product = /(?:\d+(?:√\d+)?|[A-Z]{2})[ \t]*·[ \t]*(?:\d+|√\d+|[A-Z]{2}|h)/u.source;
const power = String.raw`(?:${group}|\d+|x|\(\d+\/\d+\))\^\([−+-]?\d+\/\d+\)`;
// Only spaced arithmetic colons in the edition. Bare number pairs require a
// calculation on the right, so a ratio such as BD : DC = 2 : 5 stays intact.
const factor = String.raw`(?:${power}|${atom}°?)`;
const division = String.raw`${factor}(?: +· +${factor})*(?: +: +${factor})+`;
const notation = new RegExp(
  String.raw`(?<![\p{L}\p{N}/])(?:${division}|${power}|√\(\d+\/\d+\)|\(\d+\/\d+\)⁴|`
  + String.raw`${product}[ \t]+/[ \t]+\d+|[+−-]?${atom}[ \t]*/[ \t]*${atom})(?![\p{L}\p{N}/])`,
  'gu',
);

type Node = ReturnType<typeof mathToken>;
const op = (text: string) => mathToken('mo', text === '-' ? '−' : text);

function operand(value: string): Node[] {
  if (!value.trim()) return [mathToken('mtext', value)];
  if (value.endsWith('²')) return [powerNode(operand(value.slice(0, -1)), [mathToken('mn', 2)])];
  const root = /^(√|⁴√|∛)(\d+|\(.+\))$/u.exec(value);
  if (root) {
    const index = root[1] === '√' ? undefined : [mathToken('mn', root[1] === '∛' ? 3 : 4)];
    return [rootNode(operand(root[2]!), index)];
  }
  if (value.startsWith('(')) return [op('('), ...operand(value.slice(1, -1)), op(')')];
  if (value.includes('/')) return fraction(value);
  return (value.match(/[√∛]\d+|\d+|[A-Za-z]+|[^\s]/gu) ?? []).flatMap(token => {
    if (/^[√∛]\d/u.test(token)) return operand(token);
    if (/^\d/u.test(token)) return [mathToken('mn', token)];
    return [/^[A-Za-z]/u.test(token) ? mathToken('mi', token) : op(token)];
  });
}

function fraction(value: string): Node[] {
  const [top, bottom] = value.split('/');
  const sign = /^[+−-]/u.exec(top!)?.[0];
  const strip = (part: string) => part.trim().replace(/^\((.*)\)$/u, '$1');
  return [...(sign ? [op(sign)] : []),
    fractionNode(operand(strip(top!.slice(sign ? 1 : 0))), operand(strip(bottom!)))];
}

function divisionNodes(value: string): Node[] {
  const [first, ...divisors] = value.split(/ +: +/u);
  function factorNodes(part: string) {
    if (part.includes('^')) return nodes(part);
    return operand(part.replace(/^\((.*)\)$/u, '$1'));
  }
  const product = first!.split(/ +· +/u);
  let numerator = product.length === 1 ? factorNodes(first!) : product.flatMap((part, index) =>
    [...(index ? [op('·')] : []), ...factorNodes(part)]);
  // Division associates to the left: a : b : c = (a / b) / c.
  for (const divisor of divisors) numerator = [fractionNode(numerator, factorNodes(divisor))];
  return numerator;
}

function nodes(value: string): Node[] {
  if (value.includes(':')) return divisionNodes(value);
  const exponent = /^(.+)\^\((.+)\)$/u.exec(value);
  if (exponent) return [powerNode(operand(exponent[1]!), fraction(exponent[2]!))];
  if (value.endsWith('⁴')) return [powerNode(operand(value.slice(0, -1)), [mathToken('mn', 4)])];
  if (value.startsWith('√(')) return [rootNode(fraction(value.slice(2, -1)))];
  return fraction(value);
}

export function renderFractions(text: string, plain: (part: string) => ReactNode = part => part) {
  const result: ReactNode[] = [];
  let start = 0;
  for (const match of text.matchAll(notation)) {
    const index = match.index!;
    if (/^\d+ +: +\d+$/u.test(match[0]) &&
        !/^\s*(?:\+ *\d+ *)?=/u.test(text.slice(index + match[0].length))) continue;
    if (index > start) result.push(<Fragment key={start}>{plain(text.slice(start, index))}</Fragment>);
    // Inline MathML contributes its own ascent and descent to the surrounding line.
    const attrs: Record<string, string> = match[0].length > 24 ? { class: 'practice-long-fraction' } : {};
    result.push(<LessonSource key={index} nodes={[mathExpression(nodes(match[0]), { attrs })]}/>);
    start = index + match[0].length;
  }
  if (!start) return plain(text);
  if (start < text.length) result.push(<Fragment key={start}>{plain(text.slice(start))}</Fragment>);
  return result;
}
