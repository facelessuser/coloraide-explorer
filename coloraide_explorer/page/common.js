// What all the drawing code has in common

export const TAU = Math.PI * 2
export const AXES = [0, 1, 2]
export const FONT = '"Helvetica Neue", Helvetica, "Segoe UI", Arial, sans-serif'
export const MONO = 'ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, "Roboto Mono", monospace'
// The same grays as the 3D demo, and `style.css`. They are achromatic to not bias how colors are perceived.
export const THEMES = {
  light: {back: 0xd6 / 255, text: 0x16 / 255, muted: 0x4c / 255},
  dark: {back: 0x24 / 255, text: 0xf0 / 255, muted: 0xb4 / 255}
}

export const clamp = (v, a, b) => Math.min(b, Math.max(a, v))
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
export const css = (rgb, space = 'srgb') => `color(${space} ${rgb.map(v => v.toFixed(5)).join(' ')})`
export const gray = v => css([v, v, v])
export const tidy = v => String(Number(v.toPrecision(6)))

export function niceStep(span, count) {
  const raw = span / count
  const power = 10 ** Math.floor(Math.log10(raw))
  return [1, 2, 2.5, 5, 10].find(m => m * power >= raw * 0.999) * power
}
