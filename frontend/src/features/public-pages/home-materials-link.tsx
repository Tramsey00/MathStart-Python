import { useEffect, useId, useRef, useState, type PointerEvent } from 'react';
import './home-materials-link.css';

// The same rounded edge determines where background rays land and how much
// light the rim reflects. Only the background needs SVG filter support.
function paintLens(canvas: HTMLCanvasElement, width: number, height: number) {
    const ctx = canvas.getContext('2d');
    if (!ctx || !width || !height) return;
    const density = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.round(width * density);
    const h = Math.round(height * density);
    canvas.width = w;
    canvas.height = h;
    const rim = ctx.createImageData(w, h);
    const field = ctx.createImageData(w, h);
    const radius = Math.min(width, height) / 2;
    const bevel = Math.min(9, radius / 2);

    for (let y = 0; y < h; y++) {
        for (let x = 0; x < w; x++) {
            const i = (y * w + x) * 4;
            const dx = (x + .5) / density - width / 2;
            const dy = (y + .5) / density - height / 2;
            // Vector from the nearest point on the capsule's centre line.
            const u = Math.sign(dx) * Math.max(0, Math.abs(dx) - (width / 2 - radius));
            const v = Math.sign(dy) * Math.max(0, Math.abs(dy) - (height / 2 - radius));
            const r = Math.hypot(u, v);
            const depth = Math.max(0, radius - r);
            field.data[i] = field.data[i + 1] = 128;
            field.data[i + 3] = 255;
            if (depth >= bevel) continue;

            const nx = u / r, ny = v / r;
            // Snell's law for a curved lip flattening into a clear centre.
            const slope = 1 - depth / bevel;
            const bend = Math.asin(slope) - Math.asin(slope / 1.48);
            const shift = 112 * Math.tan(bend);
            field.data[i] = 128 - nx * shift;
            field.data[i + 1] = 128 - ny * shift;

            // A narrow key light from above left, with a softer return on
            // the opposite edge. The sides pick up the blue of the glass.
            const facing = -.62 * nx - .78 * ny;
            const light = Math.max(0, facing) + .82 * Math.max(0, -facing);
            const line = Math.exp(-(((depth - .75) / .72) ** 2));
            const glint = light ** 3 * line + light ** 6 * slope ** 2 * .48;
            const blue = (1 - light ** 2) * slope ** 3 * .55;
            const mix = glint / (glint + blue || 1);
            rim.data[i] = 56 + 199 * mix;
            rim.data[i + 1] = 122 + 133 * mix;
            rim.data[i + 2] = 255;
            rim.data[i + 3] = 255 * (glint + blue);
        }
    }
    ctx.putImageData(rim, 0, 0);
    if (!window.CSS?.supports('backdrop-filter', 'url("#lens")')) return;
    const map = document.createElement('canvas');
    map.width = w;
    map.height = h;
    const mapContext = map.getContext('2d');
    if (!mapContext) return;
    mapContext.putImageData(field, 0, 0);
    return map.toDataURL();
}

function MaterialsLens() {
    const id = useId();
    const rim = useRef<HTMLCanvasElement>(null);
    const [map, setMap] = useState<string>();
    useEffect(() => {
        const canvas = rim.current;
        if (!canvas || !window.ResizeObserver) return;
        const observer = new ResizeObserver(([entry]) => {
            if (!entry) return;
            const { width, height } = entry.contentRect;
            setMap(paintLens(canvas, width, height));
        });
        observer.observe(canvas);
        return () => observer.disconnect();
    }, []);

    return <span aria-hidden="true" className="materials-lens">
        {map && <>
            <svg width="0" height="0" focusable="false">
                <defs>
                    <filter id={id} x="0%" y="0%" width="100%" height="100%" colorInterpolationFilters="sRGB">
                        <feImage href={map} width="100%" height="100%" preserveAspectRatio="none" result="field" />
                        <feDisplacementMap in="SourceGraphic" in2="field" scale="18" xChannelSelector="R" yChannelSelector="G" />
                    </filter>
                </defs>
            </svg>
            <span className="materials-refraction" style={{ backdropFilter: `url("#${id}")` }} />
        </>}
        <canvas ref={rim} />
    </span>;
}

function aimLight({ currentTarget: link, clientX, clientY }: PointerEvent<HTMLAnchorElement>) {
    if (!link.hasAttribute('data-beam')) return;
    const rect = link.getBoundingClientRect();
    link.style.setProperty('--beam-x', `${(clientX - rect.left - rect.width / 2) * .84}px`);
    link.style.setProperty('--beam-y', `${(clientY - rect.top - rect.height / 2) * .72}px`);
}

function releaseLight({ currentTarget: link }: PointerEvent<HTMLAnchorElement>) {
    link.removeAttribute('data-beam');
    link.style.removeProperty('--beam-x');
    link.style.removeProperty('--beam-y');
}

function startLight(event: PointerEvent<HTMLAnchorElement>) {
    // A touch on a hybrid laptop can leave CSS :hover set after release.
    if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        releaseLight(event);
        return;
    }
    event.currentTarget.setAttribute('data-beam', '');
    aimLight(event);
}

export function HomeMaterialsLink() {
    return <a className="orbit-action orbit-materials-action home-materials" href="/materials"
        onPointerMove={aimLight} onPointerEnter={startLight} onPointerLeave={releaseLight} onPointerCancel={releaseLight}>
        <MaterialsLens />
        <span className="materials-label">Открыть материалы</span>
    </a>;
}
