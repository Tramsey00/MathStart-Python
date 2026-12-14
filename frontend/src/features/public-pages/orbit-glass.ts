import {
    BufferAttribute, Curve, Mesh, OrthographicCamera, Scene, ShaderMaterial, SphereGeometry,
    TubeGeometry, Vector3, WebGLRenderer,
} from 'three';
import { samplesPerTurn, spiralPoint, turns } from './orbit-curve';

class Spiral extends Curve<Vector3> {
    constructor() { super(); }

    getPoint(t: number, out = new Vector3()) {
        const [x, y] = spiralPoint(t);
        return out.set(x, -y, 0);
    }

    // Sample by angle like the SVG traveller rather than by arc length.
    getPointAt(t: number, out?: Vector3) { return this.getPoint(t, out); }
    getTangentAt(t: number, out?: Vector3) { return this.getTangent(t, out); }
}

// Analytic studio instead of a texture of the page or a transmission
// framebuffer per turn. The canvas remains transparent between strands.
const fragmentShader = `
    uniform float night;
    varying vec3 surface;
    varying vec3 axisNormal;
    varying float accent;

    float strip(float x, float width) {
        return exp(-x*x / (width*width));
    }

    vec3 studio(vec3 ray) {
        vec3 p = ray + surface * vec3(.43,.64,0.);
        float sky = smoothstep(-.7,.8,p.y - .38*p.x);
        vec3 color = mix(vec3(.10,.19,.68),vec3(.12,.73,.96),sky);
        float key = strip(p.x - .42*p.y + .54, .16);
        float fill = strip(p.y + .4*p.x + .46, .10);
        return mix(color, vec3(.94,1.,1.), min(1.,key + .65*fill));
    }

    void main() {
        vec3 n = normalize(axisNormal);
        vec3 view = vec3(0.,0.,1.);
        float cosV = clamp(n.z,0.,1.);
        float fresnel = .045 + .955 * pow(1. - cosV, 5.);
        vec3 reflected = studio(reflect(-view,n));
        vec3 ray = refract(-view,n,1./1.48);
        vec3 transmitted = studio(ray);
        transmitted.b = studio(refract(-view,n,1./1.50)).b;
        float rim = 1. - smoothstep(.16,.88,cosV);
        vec3 edge = mix(vec3(.055,.20,.63),vec3(.29,.50,.92),night);
        vec3 tint = mix(transmitted,edge,.24 + .59*rim + .14*accent);
        vec3 color = mix(tint,reflected,.28 + .58*fresnel);
        float gleam = smoothstep(.55,.96,reflected.r);
        color = mix(color,vec3(.89,.99,1.),gleam*.94);
        color *= 1. - .18*night;
        float alpha = mix(.48,.92,rim) + .36*gleam + .08*transmitted.r + .13*accent;
        gl_FragColor = vec4(color, min(1.,alpha));
    }
`;

export function mountOrbit(canvas: HTMLCanvasElement, svg: SVGSVGElement, show: (ready: boolean) => void) {
    const compact = navigator.hardwareConcurrency <= 4 || svg.clientWidth < 500;
    const renderer = new WebGLRenderer({canvas, alpha: true, antialias: true, powerPreference: 'low-power'});
    const scene = new Scene();
    const camera = new OrthographicCamera(-640, 640, 290, -290, 1, 200);
    camera.position.z = 100;
    const curve = new Spiral();
    const radius = compact ? 4.8 : 4.4;
    const tube = new TubeGeometry(curve, turns * samplesPerTurn, radius, compact ? 8 : 14, false);
    const cap = new SphereGeometry(radius, 16, 10);
    // Keep the original three stronger turns, easing into the clear glass.
    const uv = tube.getAttribute('uv');
    const weights = new Float32Array(uv.count);
    for (let i = 0; i < uv.count; i++) {
        const phase = uv.getX(i) * turns % 4;
        weights[i] = Math.max(0, Math.min(1, phase * 12, (1 - phase) * 12));
    }
    tube.setAttribute('weight', new BufferAttribute(weights, 1));
    cap.setAttribute('weight', new BufferAttribute(new Float32Array(cap.getAttribute('position').count), 1));
    const night = {value: 0};
    const material = new ShaderMaterial({
        transparent: true,
        uniforms: {night},
        vertexShader: `
            attribute float weight;
            varying vec3 surface;
            varying vec3 axisNormal;
            varying float accent;
            void main() {
                accent = weight;
                surface = (modelMatrix * vec4(position,1.)).xyz / 600.;
                axisNormal = normalMatrix * normal;
                gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.);
            }
        `,
        fragmentShader,
    });
    scene.add(new Mesh(tube, material));
    for (const t of [0, 1]) {
        const end = new Mesh(cap, material);
        curve.getPoint(t, end.position);
        scene.add(end);
    }

    // The existing SVG group animates both the canvas and the marker. Only
    // a change in resolution, theme or context requires another GPU draw.
    let visible = false, failed = false;
    renderer.debug.onShaderError = () => { failed = true; };
    function draw() {
        if (!visible || document.hidden || renderer.getContext().isContextLost()) return;
        const scale = Math.min(svg.clientWidth / 1500, svg.clientHeight / 850);
        if (!scale) return;
        const density = Math.min(compact ? 1.5 : 2, Math.max(1.4, window.devicePixelRatio));
        night.value = document.documentElement.dataset.theme === 'dark' ? 1 : 0;
        try {
            renderer.setSize(1280 * scale * density, 580 * scale * density, false);
            renderer.render(scene, camera);
            show(!failed);
        } catch { show(false); }
    }
    const lost = () => show(false);
    const size = new ResizeObserver(draw);
    const theme = new MutationObserver(draw);
    const visibility = new IntersectionObserver(([entry]) => {
        visible = !!entry?.isIntersecting;
        draw();
    });
    visibility.observe(svg);
    size.observe(svg);
    theme.observe(document.documentElement, {attributes: true, attributeFilter: ['data-theme']});
    document.addEventListener('visibilitychange', draw);
    canvas.addEventListener('webglcontextlost', lost);
    canvas.addEventListener('webglcontextrestored', draw);
    return () => {
        visible = false;
        visibility.disconnect();
        theme.disconnect();
        size.disconnect();
        document.removeEventListener('visibilitychange', draw);
        canvas.removeEventListener('webglcontextlost', lost);
        canvas.removeEventListener('webglcontextrestored', draw);
        tube.dispose();
        cap.dispose();
        material.dispose();
        renderer.dispose();
    };
}
