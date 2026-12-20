import {renderToStaticMarkup} from 'react-dom/server';
import {expect, it} from 'vitest';
import {OrbitGeometry} from '../src/features/public-pages/orbit-geometry';
import {HomeMaterialsLink} from '../src/features/public-pages/home-materials-link';

it('ships the orbit and a bounded working materials link before effects run', () => {
  const page = document.createElement('div');
  page.innerHTML = renderToStaticMarkup(<><OrbitGeometry/><HomeMaterialsLink/></>);
  expect(page.querySelector('.orbit-fallback')?.getAttribute('visibility')).toBe('visible');
  expect(page.querySelector('foreignObject')?.getAttribute('visibility')).toBe('hidden');
  expect(page.querySelector('a[href="/materials"]')?.textContent).toBe('Открыть материалы');
  expect(page.querySelector('.materials-lens canvas')?.getAttribute('width')).toBe('0');
});
