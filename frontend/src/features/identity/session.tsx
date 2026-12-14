import {createContext,useCallback,useContext,useEffect,useRef,useState,type ReactNode} from 'react';
import {createApiClient} from '../../shared/api/client';
import type {IdentityContracts} from '../../shared/api/generated/identity-contracts';
import {IdentityIcon} from './identity-icon';
export const api=createApiClient();
export type User=IdentityContracts['get_me']['response']['data'];
type Session={user:User|null;status:'checking'|'ready'|'error';refresh:()=>Promise<User|null|undefined>;sessionChanged:()=>void};
const Context=createContext<Session|null>(null);
export function SessionProvider({children}:{children:ReactNode}){
 const [user,setUser]=useState<User|null>(null),[status,setStatus]=useState<Session['status']>('checking');
 const pending=useRef<AbortController|null>(null);
 const channel=useRef<BroadcastChannel|null>(null);

 const clear=useCallback(()=>{
  pending.current?.abort();
  pending.current=null;
  setUser(null);
  setStatus('checking');
 },[]);

 const sessionChanged=useCallback(()=>{
  clear();
  channel.current?.postMessage('changed');
 },[clear]);

 const refresh=useCallback(async ()=>{
  // An explicit refresh after login/logout needs a read of the new session.
  pending.current?.abort();
  const controller=new AbortController();
  pending.current=controller;
  try{
   const r=await api.call('get_me',{signal:controller.signal});
   if(controller.signal.aborted)return undefined;
   if(r.ok){setUser(r.value.data);setStatus('ready');return r.value.data;}
   setUser(null);
   if(r.error.code==='AUTHENTICATION_REQUIRED'){setStatus('ready');return null;}
   setStatus('error');return undefined;
  }finally{
   if(pending.current===controller)pending.current=null;
  }
 },[]);

 useEffect(()=>{
  let mounted=true;
  const update=()=>{if(!pending.current)void refresh();};
  const onSessionChange=()=>{clear();void refresh();};
  const onPageShow=(event:PageTransitionEvent)=>{if(event.persisted)onSessionChange();};
  const notifications=typeof BroadcastChannel==='undefined'?null:new BroadcastChannel('mathstart-session');
  channel.current=notifications;
  notifications?.addEventListener('message',onSessionChange);
  queueMicrotask(()=>{if(mounted)update();});
  window.addEventListener('focus',update);
  window.addEventListener('pageshow',onPageShow);
  return ()=>{
   mounted=false;
   pending.current?.abort();
   pending.current=null;
   notifications?.close();
   channel.current=null;
   window.removeEventListener('focus',update);
   window.removeEventListener('pageshow',onPageShow);
  };
 },[clear,refresh]);

 return <Context.Provider value={{user,status,refresh,sessionChanged}}>{children}</Context.Provider>;
}
const neutral:Session={user:null,status:'checking',refresh:async()=>undefined,sessionChanged:()=>{}};
export function useSession(){return useContext(Context)??neutral;}
export function safeReturn(value:string|null){
 if(!value||!value.startsWith('/')||value.startsWith('//')||/[\\\u0000-\u0020]/.test(value)||/%(?:2f|5c|0[0-9a-f]|1[0-9a-f]|20|25)/i.test(value))return '/account/';
 try{const url=new URL(value,'https://mathstart.invalid');if(url.origin!=='https://mathstart.invalid'||/^\/auth(?:\/|$)/i.test(decodeURIComponent(url.pathname)))return '/account/';return url.pathname+url.search+url.hash;}catch{return '/account/';}
}
export function AuthLink(){const {user,status}=useSession();
 if(status==='checking')return <span className="site-auth-link" aria-busy="true" role="status" aria-label="Проверяем сессию">
  <IdentityIcon name="user"/><span aria-hidden="true" className="site-auth-full">Личный кабинет</span><span className="site-auth-short" aria-hidden="true">Кабинет</span>
 </span>;
 const label=status==='error'?'Вход недоступен':user?'Личный кабинет':'Войти';
 return <a className="site-auth-link" href={user||status!=='ready'?'/account/':'/auth?mode=login'} aria-label={label} data-authenticated={Boolean(user)}><IdentityIcon name="user"/><span className="site-auth-full">{label}</span>{user&&<span className="site-auth-short" aria-hidden="true">Кабинет</span>}</a>;
}
