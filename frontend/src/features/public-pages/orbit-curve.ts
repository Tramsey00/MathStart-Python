export const turns = 11;
export const samplesPerTurn = 144;

export function spiralPoint(t: number) {
    const angle = t * turns * Math.PI * 2;
    return [(630 - 280 * t) * Math.cos(angle), (278 - 193 * t) * Math.sin(angle)] as const;
}
