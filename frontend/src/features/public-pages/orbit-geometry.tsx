import { useEffect, useRef, useState } from 'react';
import { samplesPerTurn, spiralPoint, turns } from './orbit-curve';

function makeSpiral() {
    const sampleCount = turns * samplesPerTurn;
    const points = Array.from({ length: sampleCount + 1 }, (_, index) => spiralPoint(index / sampleCount));
    const pathFrom = (samples: typeof points) => samples.map(([x, y], index) =>
        `${index ? 'L' : 'M'}${x.toFixed(3)} ${y.toFixed(3)}`).join(' ');
    return {
        path: pathFrom(points),
        majorPaths: [0, 4, 8].map(turn => pathFrom(points.slice(turn * samplesPerTurn, (turn + 1) * samplesPerTurn + 1))),
    };
}

const { path, majorPaths } = makeSpiral();

export function OrbitGeometry() {
    const canvas = useRef<HTMLCanvasElement>(null);
    const [ready, setReady] = useState<boolean | null>(null);
    useEffect(() => {
        const node = canvas.current;
        const svg = node?.closest('svg');
        if (!node || !svg || !window.WebGL2RenderingContext || !window.ResizeObserver || !window.IntersectionObserver) {
            setReady(false);
            return;
        }
        let disposed = false;
        let release: (() => void) | undefined;
        const observer = new IntersectionObserver(([entry]) => {
            if (!entry?.isIntersecting) return;
            observer.disconnect();
            void import('./orbit-glass').then(({ mountOrbit }) => {
                if (!disposed) release = mountOrbit(node, svg, value => { if (!disposed) setReady(value); });
            }).catch(() => { if (!disposed) setReady(false); });
        });
        observer.observe(svg);
        return () => {
            disposed = true;
            observer.disconnect();
            release?.();
        };
    }, []);

    return <svg className="orbit-artwork-svg" viewBox="-100 -100 1500 850" fill="none" aria-hidden="true" focusable="false">
        <defs>
            <linearGradient id="orbit-impulse">
                <stop stopColor="var(--pulse-ice)" stopOpacity="0" />
                <stop offset=".18" stopColor="var(--pulse-ice)" />
                <stop offset=".5" stopColor="var(--pulse-core)" />
                <stop offset=".82" stopColor="var(--pulse-ice)" />
                <stop offset="1" stopColor="var(--pulse-ice)" stopOpacity="0" />
            </linearGradient>
        </defs>
        <ellipse className="orbit-hit-area" cx="0" cy="0" rx="680" ry="330" transform="translate(715 335) rotate(-26)" fill="transparent" />
        <g className="orbit-field"><g transform="translate(715 335) rotate(-26)">
            <g className="orbit-fallback" visibility={ready ? 'hidden' : 'visible'}>
                <defs><path id="orbit-static" d={path}/></defs>
                <use href="#orbit-static" className="orbit-line" />
                <use href="#orbit-static" className="orbit-glint" />
                {majorPaths.map(segment => <path key={segment} d={segment} className="orbit-line orbit-line-major" />)}
            </g>
            <foreignObject x="-640" y="-290" width="1280" height="580" pointerEvents="none" visibility={ready ? 'visible' : 'hidden'}>
                <canvas ref={canvas} style={{display:'block', width:'100%', height:'100%'}} />
            </foreignObject>
            {/* One offset path anchors both the point and its short, tangential light. */}
            <g className="orbit-traveller" style={{ offsetPath: `path("${path}")`, offsetRotate: 'auto' }}>
                <path d="M-14 0 Q0 -8 14 0 Q0 8 -14 0Z" fill="url(#orbit-impulse)" />
                <circle className="orbit-coordinate" r="6.8" fill="var(--pulse-core)" stroke="var(--pulse-halo)" strokeWidth="2" />
            </g>
        </g></g>
    </svg>;
}
