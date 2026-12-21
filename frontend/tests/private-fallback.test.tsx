import {describe, expect, it} from 'vitest';
import {renderToStaticMarkup} from 'react-dom/server';
import {MemoryRouter} from 'react-router';
import {HydrateFallback} from '../src/app/root';

describe('production private shell hydration', () => {
  const render = (path:string) => renderToStaticMarkup(
    <MemoryRouter initialEntries={[path]}><HydrateFallback/></MemoryRouter>,
  );

  it('uses the same empty fallback at build-time / and private browser paths', () => {
    const built = render('/');
    for (const path of ['/auth?mode=login', '/auth?mode=register', '/account/', '/account/?section=notes']) {
      expect(render(path)).toBe(built);
    }
  });

  it('leaves navigation and footer ownership to the resolved route', () => {
    const built = render('/');
    expect(built).toContain('aria-busy="true"');
    expect(built).not.toContain('ms-site-header');
    expect(built).not.toContain('ms-site-footer');
    expect(built).not.toContain('<nav');
  });
});
