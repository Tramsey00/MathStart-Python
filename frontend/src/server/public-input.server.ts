import { readFileSync } from "node:fs";
import type { PublicPageView } from "./public-types";
type Projection = { release_id: string; manifest_digest: string; routes: Record<string, PublicPageView> };
let projection: { input: string; data: Projection } | undefined;

export async function loadPublicPage(path:string):Promise<PublicPageView> {
  const input=process.env.MATHSTART_PUBLIC_VIEW;
  if(!input) throw new Response("Verified publication input required",{status:503});
  // The projection is process-local and prepared before startup or build.
  // The editable lesson document is still read separately for each HMR load.
  if (projection?.input !== input) {
    projection = { input, data: JSON.parse(readFileSync(input, "utf8")) as Projection };
  }
  const data = projection.data;
  if (!Object.hasOwn(data.routes, path)) throw new Response("Unknown publication page", {status:404});
  const view = data.routes[path]!;
  if (view.context.pinned_release.release_id!==data.release_id || view.context.pinned_release.manifest_digest!==data.manifest_digest)
    throw new Response("Publication projection does not match its pin",{status:503});
  if (import.meta.env.DEV && process.env.MATHSTART_DEV_MODE === '1') {
    const { currentLessonView } = await import('./dev-public-input.server');
    if (view.public_design === 'catalogue' && view.public_catalogue) {
      // Use the ordinary proxy so the API receives the trusted public Host.
      // Keep the cached projection intact and navigation available during API restarts.
      try {
        const response = await fetch(new URL('/api/v1/assisted-topics/', process.env.MATHSTART_DEV_ORIGIN), {
          cache: 'no-store', redirect: 'error',
        });
        if (response.ok) {
          const { data } = await response.json();
          if (Array.isArray(data) && data.every(slug => typeof slug === 'string')) {
            return { ...view, public_catalogue: { ...view.public_catalogue, assistedTopics: data } };
          }
        }
      } catch {
        // No availability information for this request.
      }
      return view;
    }
    return currentLessonView(view);
  }
  return view;
}
