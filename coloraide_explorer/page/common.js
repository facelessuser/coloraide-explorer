// What all the drawing code has in common

export const TAU = Math.PI * 2
export const AXES = [0, 1, 2]
export const FONT = '"Helvetica Neue", Helvetica, "Segoe UI", Arial, sans-serif'
export const MONO = 'ui-monospace, "SF Mono", SFMono-Regular, Menlo, Consolas, "Roboto Mono", monospace'
// The same grays as the 3D demo, and `style.css`. They are achromatic to not bias how colors are perceived.
export const THEMES = {
  // Plots are on something of their own, and their grid has the color of the page, as in the default theme of Plotly
  light: {back: 1, text: 0x16 / 255, muted: 0x4c / 255, plot: '#ebebeb'},
  dark: {back: 0x24 / 255, text: 0xf0 / 255, muted: 0xb4 / 255, plot: '#3c3c3c'}
}

export const clamp = (v, a, b) => Math.min(b, Math.max(a, v))
export const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
export const css = (rgb, space = 'srgb') => `color(${space} ${rgb.map(v => v.toFixed(5)).join(' ')})`
export const gray = v => css([v, v, v])
export const tidy = v => String(Number(v.toPrecision(6)))

const DEGREES = [1, 2, 5, 10, 15, 30, 45, 60, 90, 180, 360]
// Hues are not always in degrees. What a full turn is tells what they are in.
const isRadians = turn => Math.abs(turn - TAU) < 1e-9

// The smallest step that suits angles and that is no less than what is needed
export function angleStep(least, turn) {
  const whole = turn === 360 ? 1 : turn / 360
  return turn === 360 || isRadians(turn) ? (DEGREES.find(s => s * whole >= least) || 360) * whole : undefined
}

export function angle(v, turn) {
  if (turn === 360) {
    return `${tidy(v)}°`
  }
  if (!isRadians(turn)) {
    return tidy(v)
  }
  // Whole degrees are simple parts of π, and anything else is better as a number
  const top = Math.round(v / Math.PI * 180)
  if (Math.abs(v / Math.PI * 180 - top) > 1e-6) {
    return `${tidy(v)} rad`
  }
  if (!top) {
    return '0'
  }
  let [a, b] = [Math.abs(top), 180]
  while (b) {
    [a, b] = [b, a % b]
  }
  const [over, under] = [Math.abs(top) / a, 180 / a]
  return `${top < 0 ? '-' : ''}${over === 1 ? '' : over}π${under === 1 ? '' : `/${under}`}`
}

export function niceStep(span, count) {
  const raw = span / count
  const power = 10 ** Math.floor(Math.log10(raw))
  return [1, 2, 2.5, 5, 10].find(m => m * power >= raw * 0.999) * power
}
