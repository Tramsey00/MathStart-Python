import type { PracticeFigure } from '../../shared/exercise/dispatcher';

export function BankFigure({ figure }: { figure: PracticeFigure }) {
  return <div className="practice-figure" role="region" aria-label="Рисунок к заданию" tabIndex={0}>
    <img alt={figure.alt} src={'data:image/svg+xml;base64,' + figure.svg}/>
  </div>;
}
