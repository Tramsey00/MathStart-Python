import {SessionProvider} from '../features/identity/session';
import {ProgressSummaryProvider} from '../features/identity/progress-summary';
import type { ReactNode } from "react";
import { Links, Meta, Outlet, Scripts, ScrollRestoration, isRouteErrorResponse, useMatches, useLocation } from "react-router";
import type { Route } from "./+types/root";
import { SiteShell } from "../shared/ui/site-shell";
import { readStaffCapabilities } from "../shared/api/staff-capabilities";
import { PageStatus } from "../features/public-pages/page-status";
import { SkipLink } from "../shared/ui/components";
import siteCss from "../../../static/mathstart/css/site.css?url";
import type { PublicPageView } from "../server/public-types";
import lessonRuntimeCss from '../shared/lesson/runtime.css?url';
import golosFont from '../shared/styles/fonts/golos-text-variable.ttf?url';
import publicDesignCss from '../features/public-pages/public-design.css?url';

export const links: Route.LinksFunction = () => [{ rel: "stylesheet", href: siteCss }];
export const meta: Route.MetaFunction = () => [{ title: "MathStart" }];

// Keep document Layout identical during fallback and hydration.
export function Layout({ children }: { children: ReactNode }) {
  const path=useLocation().pathname;
  const view=useMatches().map(m=>m.data).find((d):d is PublicPageView=>!!d && typeof d === "object" && "canonical_url" in d && "page" in d);
  return (
    <html lang="ru" suppressHydrationWarning>
      <head>
        <meta charSet="UTF-8" />
        {/* A single face survives route stylesheet swaps and Vite hydration. */}
        <style>{`@font-face{font-family:"Golos Text";src:url("${golosFont}") format("truetype");font-style:normal;font-weight:400 900;font-display:swap}`}</style>
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <script dangerouslySetInnerHTML={{__html:"try{var m=localStorage.getItem('mathstart-mode');document.documentElement.dataset.theme=m==='dark'||m!=='light'&&matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}catch(e){document.documentElement.dataset.theme=matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light'}"}}/>
        {(path==='/'||path.startsWith('/account/'))&&<style>{'body{margin:0;background:#f1f3fc}html[data-theme=dark] body{background:#141a31}'}</style>}
        {view ? <>
          {view.public_design === 'home' && <link rel="preload" href={golosFont} as="font" type="font/ttf" crossOrigin="anonymous"/>}
          <title>{view.page.seo.title}</title>
          <meta name="description" content={view.page.seo.description}/>
          <meta name="robots" content="index, follow"/>
          {(view.public_design || view.page.renderer_version === 'react-v1') && <link rel="icon" href="data:,"/>}
          <link rel="canonical" href={view.canonical_url}/>
          <meta property="og:site_name" content="MathStart"/>
          <meta property="og:title" content={view.page.seo.title}/>
          <meta property="og:description" content={view.page.seo.description}/>
          <meta property="og:url" content={view.canonical_url}/>
          <meta property="og:locale" content="ru_RU"/>
          <meta property="og:type" content={view.page.page_type === "topic" ? "article" : "website"}/>
          <meta name="twitter:card" content="summary"/>
          {!view.public_design && view.page.assets.filter(a=>a.kind === "style").map(a=><link key={a.url} rel="stylesheet" href={a.url}/>)}
          {view.public_design ? <link rel="stylesheet" href={publicDesignCss}/> : view.page.renderer_version === 'react-v1' ? <link rel="stylesheet" href={lessonRuntimeCss}/> : null}
        </> : <><Meta/><Links/><link rel="icon" href="data:,"/></>}
      </head>
      <body className={view?.public_design === 'home' ? 'landing-page' : view?.public_design === 'catalogue' ? 'catalogue-page' : view?.page.renderer_version === 'react-v1' ? 'lesson-page' : undefined}>
        {children}
        {!view?.public_design && view?.page.assets.filter(a=>a.kind === "script").map(a=><script key={a.url} src={a.url}/>)}
        <ScrollRestoration/><Scripts/>
      </body>
    </html>
  );
}

function AppContent() {
  const view = useMatches().map(match => match.data).find((data): data is PublicPageView => !!data && typeof data === 'object' && 'canonical_url' in data && 'page' in data);
  const skip = useMatches().flatMap(match => {
    const handle = match.handle;
    if (!handle || typeof handle !== "object" || !("skipLink" in handle)) return [];
    const value = handle.skipLink;
    return value && typeof value === "object" && "target" in value && "label" in value
      && typeof value.target === "string" && typeof value.label === "string"
      ? [{target: value.target, label: value.label}] : [];
  }).at(-1);
  if (useMatches().some(m => m.id === 'public-not-found' ||
      (m.handle as {boundary?:string}|undefined)?.boundary === 'account' ||
      (m.handle as {boundary?:string}|undefined)?.boundary === 'staff' && !readStaffCapabilities().own_password)) return <Outlet/>;
  if (view?.public_design || view?.page.renderer_version === 'react-v1') return <Outlet/>;
  return <SiteShell skipLink={skip ? <SkipLink target={skip.target}>{skip.label}</SkipLink> : undefined}><Outlet /></SiteShell>;
}

// Build-time shell has no user/session/API state.
export function HydrateFallback() {
  const path=useLocation().pathname;
  if(path==='/auth'||path.startsWith('/account/'))return <main id="identity-main" aria-busy="true"/>;
  return <SiteShell><main id="main-content" tabIndex={-1} aria-busy="true" /></SiteShell>;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const missing = isRouteErrorResponse(error) && error.status === 404;
  return <>
    <title>{missing ? 'Страница не найдена | MathStart' : 'Не удалось открыть страницу | MathStart'}</title>
    <meta name="robots" content="noindex, nofollow" />
    <PageStatus missing={missing} />
  </>;
}

export default function App(){
  return <SessionProvider><ProgressSummaryProvider><AppContent/></ProgressSummaryProvider></SessionProvider>;
}
