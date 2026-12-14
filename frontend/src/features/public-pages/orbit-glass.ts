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

// The studio is sampled analytically. Integrate each softbox over the
// pixel footprint so narrow reflections do not break up on diagonals.
const fragmentShader = `
    uniform float night;
    varying vec3 surface;
    varying vec3 axisNormal;
    varying float accent;

    float softbox(float d, float width) {
        float pixel = fwidth(d);
        float spread = sqrt(width * width + pixel * pixel / 6.);
        return width / spread * exp(-d * d / (spread * spread));
    }

    void main() {
        vec3 n = normalize(axisNormal);
        vec3 incident = vec3(0., 0., -1.);
        vec3 reflected = reflect(incident, n);
        vec3 refracted = refract(incident, n, 1. / 1.49);
        float fresnel = .039 + .961 * pow(1. - clamp(n.z, 0., 1.), 5.);

        // Model the depth of the studio in the spiral's own coordinates.
        // Lower turns catch the cobalt flag, upper turns face a pale sky.
        float front = 1. - smoothstep(-.38, .31, surface.y + .09 * surface.x);
        float sky = smoothstep(-.85, .85, refracted.y - .46 * refracted.x
                                + surface.y - .39 * surface.x);
        vec3 cobalt = mix(vec3(.045,.15,.65), vec3(.23,.39,.86), night);
        vec3 azure = mix(vec3(.025,.56,.91), vec3(.20,.64,.87), night);
        vec3 glass = mix(cobalt, azure, sky * (.91 - .40 * front));

        // Long, opposed studio panels. Use the reflected direction for
        // the key and the transmitted ray for the softer internal return.
        vec2 keyAxis = vec2(-.37,.929);
        float key = softbox(dot(reflected.xy,keyAxis) + .28 * surface.x - .52, .23);
        float fill = softbox(dot(refracted.xy,keyAxis) + .09 * surface.y - .18, .085);
        float side = softbox(reflected.x + .21 * surface.y - .69, .26);
        float rim = smoothstep(.34, .94, length(n.xy));
        float light = key * (.78 - .28 * front) + fill * .39 + side * .24;
        vec3 silver = mix(vec3(.89,.99,1.),vec3(.62,.85,1.),night);
        vec3 edge = mix(cobalt, azure, .18 + .52 * sky);
        vec3 color = mix(glass, edge, rim);
        color = mix(color, silver, min(.94, light * (1. - .68 * rim) + .30 * fresnel));
        float opacity = .24 + .16 * front + .09 * accent + .51 * rim + .28 * light;
        gl_FragColor = vec4(color, min(.97, opacity) * (1. - .14 * night));
    }
`;

export function mountOrbit(canvas: HTMLCanvasElement, svg: SVGSVGElement, show: (ready: boolean) => void) {
    const compact = navigator.hardwareConcurrency <= 4 || svg.clientWidth < 500;
    const renderer = new WebGLRenderer({canvas, alpha: true, antialias: true, powerPreference: 'low-power'});
    const scene = new Scene();
    const camera = new OrthographicCamera(-640, 640, 290, -290, 1, 200);
    camera.position.z = 100;
    const curve = new Spiral();
    // Subdivide the analytic curve without changing the SVG motion path.
    const radius = compact ? 4.1 : 3.65;
    const sides = compact ? 12 : 20;
    const steps = turns * samplesPerTurn * (compact ? 1 : 2);
    const tube = new TubeGeometry(curve, steps, radius, sides, false);
    const cap = new SphereGeometry(radius, sides, sides / 2, 0, Math.PI);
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
        // Only the outward hemisphere is drawn. A whole transparent sphere
        // would stack two layers of glass at the join.
        const outward = curve.getTangent(t).multiplyScalar(t === 0 ? -1 : 1);
        end.quaternion.setFromUnitVectors(new Vector3(0, 0, 1), outward);
        scene.add(end);
    }

    // The existing SVG group animates both the canvas and the marker. Only
    // a change in resolution, theme or context requires another GPU draw.
    let visible = false, failed = false;
    renderer.debug.onShaderError = () => { failed = true; };
    function draw() {
        if (!visible || document.hidden || renderer.getContext().isContextLost()) return;
        // Include viewBox fitting and the desktop CSS scale, independent of
        // the rotation of the animated group. Bound total MSAA storage.
        const matrix = svg.getScreenCTM();
        const scale = matrix ? Math.hypot(matrix.a, matrix.b) : Math.min(svg.clientWidth / 1500, svg.clientHeight / 850);
        if (!scale) return;
        const density = Math.min(compact ? 2.5 : 3, Math.max(2, window.devicePixelRatio * 1.5));
        const width = Math.min(compact ? 1440 : 2160, Math.round(1280 * scale * density));
        night.value = document.documentElement.dataset.theme === 'dark' ? 1 : 0;
        try {
            if (canvas.width !== width || canvas.height !== Math.round(width * 580 / 1280)) {
                renderer.setSize(width, Math.round(width * 580 / 1280), false);
            }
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
