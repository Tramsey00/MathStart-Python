import './home-materials-link.css';
import { useEffect, useRef, type PointerEvent, type ButtonHTMLAttributes } from 'react';

// Sample the studio lights through a rounded rectangle. A single continuous
// surface replaces the stretched displacement texture and masked highlights.
function paintGlass(canvas: HTMLCanvasElement, width: number, height: number) {
    const ctx = canvas.getContext('2d');
    if (!ctx || !width || !height) return;
    const density = Math.min(2, window.devicePixelRatio || 1);
    const w = Math.round(width * density), h = Math.round(height * density);
    canvas.width = w;
    canvas.height = h;
    const pixels = ctx.createImageData(w, h);
    const radius = Math.min(width / 2, height / 2, parseFloat(getComputedStyle(canvas).borderTopLeftRadius));
    for (let y = 0; y < h; y++) {
        const dy = ((y + .5) / h - .5) * height;
        const v = Math.sign(dy) * Math.max(0, Math.abs(dy) - height / 2 + radius);
        for (let x = 0; x < w; x++) {
            const dx = ((x + .5) / w - .5) * width;
            const u = Math.sign(dx) * Math.max(0, Math.abs(dx) - width / 2 + radius);
            const r = Math.hypot(u, v);
            const depth = Math.max(0, radius - r);
            const slope = Math.max(0, 1 - depth / 6);
            const bend = Math.asin(slope) - Math.asin(slope / 1.48);
            const nx = u / (r || 1), ny = v / (r || 1);
            const rayX = (dx - nx * 9 * Math.tan(bend)) / width;
            const rayY = (dy - ny * 9 * Math.tan(bend)) / height;
            const key = -.62 * nx - .78 * ny;
            const edge = Math.exp(-(((depth - .85) / .64) ** 2));
            const reflection = edge * (.19 + .68 * Math.max(0, key) + .34 * Math.max(0, -key));
            const strip = Math.exp(-(((rayX - rayY * .25 + .39) / .21) ** 2));
            const ice = Math.min(1, .6 * strip + .55 * slope);
            const i = (y * w + x) * 4;
            pixels.data[i] = 37 + 195 * reflection;
            pixels.data[i + 1] = 103 + 110 * ice + 117 * reflection;
            pixels.data[i + 2] = 255;
            pixels.data[i + 3] = 255 * Math.min(1, reflection + .26 * strip + .42 * slope ** 2);
        }
    }
    ctx.putImageData(pixels, 0, 0);
}

function MaterialsLens({bounded=false}:{bounded?:boolean}) {
    const rim = useRef<HTMLCanvasElement>(null);
    useEffect(() => {
        const canvas = rim.current;
        if (!canvas || !window.ResizeObserver) return;
        const observer = new ResizeObserver(([entry]) => {
            if (!entry) return;
            const { width, height } = entry.contentRect;
            paintGlass(canvas, width, height);
        });
        observer.observe(bounded ? canvas.parentElement! : canvas);
        return () => observer.disconnect();
    }, [bounded]);

    return <span aria-hidden="true" className="materials-lens">
        <canvas ref={rim} width={0} height={0} />
    </span>;
}

function aimLight({ currentTarget: link, clientX, clientY }: PointerEvent<HTMLElement>) {
    if (!link.hasAttribute('data-beam')) return;
    const rect = link.getBoundingClientRect();
    link.style.setProperty('--beam-x', `${(clientX - rect.left - rect.width / 2) * .84}px`);
    link.style.setProperty('--beam-y', `${(clientY - rect.top - rect.height / 2) * .72}px`);
}

function releaseLight({ currentTarget: link }: PointerEvent<HTMLElement>) {
    link.removeAttribute('data-beam');
    link.style.removeProperty('--beam-x');
    link.style.removeProperty('--beam-y');
}

function startLight(event: PointerEvent<HTMLElement>) {
    // A touch on a hybrid laptop can leave CSS :hover set after release.
    if (event.pointerType !== 'mouse' || window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
        releaseLight(event);
        return;
    }
    event.currentTarget.setAttribute('data-beam', '');
    aimLight(event);
}

const lightEvents = {
    onPointerMove: aimLight, onPointerEnter: startLight, onPointerLeave: releaseLight, onPointerCancel: releaseLight,
};

export function CompactMaterialsAction({children}: {children: string}) {
    return <span className="home-materials compact-materials" {...lightEvents}>
        <MaterialsLens bounded />
        <span className="materials-label">{children}</span>
    </span>;
}

export function HomeMaterialsLink() {
    return <a className="orbit-action orbit-materials-action home-materials" href="/materials"
        {...lightEvents}>
        <MaterialsLens />
        <span className="materials-label">Открыть материалы</span>
    </a>;
}

// Shared action shell preserves native button semantics and the approved glass lens.
export function MaterialsButton({children,className,...props}: ButtonHTMLAttributes<HTMLButtonElement> & {children:string}) {
    return <button type="button" {...props} className={['materials-button',className].filter(Boolean).join(' ')}>
        <CompactMaterialsAction>{children}</CompactMaterialsAction>
    </button>;
}
