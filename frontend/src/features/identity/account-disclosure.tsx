import {useId,useState,type ReactNode} from 'react';

export function AccountDisclosure({label,children,className}:{label:ReactNode;children:ReactNode;className:string}) {
  const id=useId();
  const [expanded,setExpanded]=useState(false);
  const [visited,setVisited]=useState(false);
  return <div className={className}>
    <button className="account-disclosure" type="button" aria-controls={id} aria-expanded={expanded}
      onClick={()=>{setVisited(true);setExpanded(v=>!v)}}>
      {label}
      <svg className="disclosure-plus" width="20" height="20" viewBox="0 0 20 20" fill="none"
        stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" aria-hidden="true">
        <path d="M3 10h14m-7-7v14"/>
      </svg>
    </button>
    <div id={id} className="disclosure-panel" inert={!expanded}>
      <div>{visited && children}</div>
    </div>
  </div>;
}
