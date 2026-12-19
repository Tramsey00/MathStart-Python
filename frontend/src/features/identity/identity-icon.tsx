type IconName = 'user' | 'lock' | 'book' | 'shield' | 'logout' | 'history' | 'training' | 'progress' | 'bookmark' | 'pencil' | 'trash' | 'plus';

// Small interface icons, using the same round line treatment as the site chrome.
export function IdentityIcon({name}: {name: IconName}) {
  return <svg className="identity-icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    {name === 'user' && <><circle cx="12" cy="8" r="4"/><path d="M4 21v-2a8 8 0 0 1 16 0v2"/></>}
    {name === 'lock' && <><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/><path d="M12 14v3"/></>}
    {name === 'book' && <><path d="M12 5v16M3 3h5a4 4 0 0 1 4 2 4 4 0 0 1 4-2h5v16h-5a4 4 0 0 0-4 2 4 4 0 0 0-4-2H3Z"/></>}
    {name === 'training' && <><circle cx="11" cy="13" r="9"/><circle cx="11" cy="13" r="5"/><path d="m11 13 9-9m-3 3V3m0 4h4"/></>}
    {name === 'pencil' && <path d="m15 5 4 4M4 20l4.6-1 12-12a2.8 2.8 0 0 0-4-4l-12 12L4 20Z"/>}
    {name === 'trash' && <path d="M3 6h18M9 6V3h6v3m-10 0 1 14a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1l1-14M10 10v7m4-7v7"/>}
    {name === 'plus' && <path d="M5 12h14M12 5v14"/>}
    {name === 'bookmark' && <path d="M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16l-7-4.5Z"/>}
    {name === 'history' && <><circle cx="12" cy="12" r="8"/><path d="M12 7v5l3 2"/></>}
    {name === 'progress' && <path d="M4 20h16M7 16v-4m5 4V8m5 8V4"/>}
    {name === 'shield' && <><path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6Z"/><path d="m9 12 2 2 4-4"/></>}
    {name === 'logout' && <><path d="M10 4H4v16h6M10 12h11m-4-4 4 4-4 4"/></>}
  </svg>;
}
