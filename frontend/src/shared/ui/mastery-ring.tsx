export function MasteryRing({value, dial = false}: {value:number; dial?:boolean}) {
  return <svg className="mastery-ring" viewBox="0 0 120 120" aria-hidden="true" fill="none">
    {dial && Array.from({length: 50}, (_, i) =>
      <path key={i} transform={`rotate(${i * 7.2} 60 60)`} d={i % 5 ? 'M60 2v2' : 'M60 1v5'}
        stroke="currentColor" opacity={i % 5 ? .3 : .7}/>)}
    <g transform="rotate(-90 60 60)" strokeWidth={dial ? 8 : 12}>
      <circle cx="60" cy="60" r="48" stroke="var(--border)"/>
      <circle cx="60" cy="60" r="48" stroke="currentColor" pathLength="100"
        strokeDasharray="100" strokeDashoffset={100 - value}/>
    </g>
    {!dial && <path d="M40 74V60m20 14V45m20 29V32" stroke="currentColor" strokeLinecap="round" strokeWidth="8"/>}
  </svg>;
}
