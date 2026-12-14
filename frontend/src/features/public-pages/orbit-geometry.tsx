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
    const [ready, setReady] = useState(false);
    useEffect(() => {
        const node = canvas.current;
        const svg = node?.closest('svg');
        if (!node || !svg || !window.WebGL2RenderingContext || !window.ResizeObserver) return;
        let disposed = false;
        let release: (() => void) | undefined;
        const observer = new IntersectionObserver(([entry]) => {
            if (!entry?.isIntersecting) return;
            observer.disconnect();
            void import('./orbit-glass').then(({ mountOrbit }) => {
                if (!disposed) release = mountOrbit(node, svg, setReady);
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
            <radialGradient id="orbit-bead" cx=".28" cy=".22" r=".82">
                <stop stopColor="#f5ffff" /><stop offset=".27" stopColor="#70e6ff" />
                <stop offset=".64" stopColor="#225cdb" /><stop offset="1" stopColor="#102d86" />
            </radialGradient>
        </defs>
        <ellipse className="orbit-hit-area" cx="0" cy="0" rx="680" ry="330" transform="translate(715 335) rotate(-26)" fill="transparent" />
        <g className="orbit-field"><g transform="translate(715 335) rotate(-26)">
            <g visibility={ready ? 'hidden' : 'visible'}>
                <path d={path} className="orbit-line" />
                {majorPaths.map(segment => <path key={segment} d={segment} className="orbit-line orbit-line-major" />)}
            </g>
            <foreignObject x="-640" y="-290" width="1280" height="580" pointerEvents="none" visibility={ready ? 'visible' : 'hidden'}>
                <canvas ref={canvas} style={{display:'block', width:'100%', height:'100%'}} />
            </foreignObject>
            <g className="orbit-traveller" style={{ offsetPath: `path("${path}")`, offsetRotate: '0deg' }}>
                <circle r="9" fill="url(#orbit-bead)" stroke="var(--foreground)" strokeWidth="1.8" />
            </g>
        </g></g>
    </svg>;
}
