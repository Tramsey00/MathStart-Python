import type {Attributes, HTMLAttributes} from 'react';

// MathML Core elements emitted by the exercise preview and lesson notation.
type MathAttributes = Attributes & HTMLAttributes<MathMLElement>;
declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      math: MathAttributes & {display?: 'inline' | 'block'};
      mrow: MathAttributes;
      mi: MathAttributes;
      mn: MathAttributes;
      mo: MathAttributes;
      mtext: MathAttributes;
      msup: MathAttributes;
      msqrt: MathAttributes;
      mfrac: MathAttributes;
    }
  }
}
