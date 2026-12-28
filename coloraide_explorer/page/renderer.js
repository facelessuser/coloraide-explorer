// Draws a scene. It knows nothing about controls or where the numbers come from, so that a window and an image that is
// created without one are drawn by exactly the same code.

import {AXES, FONT, MONO, TAU, THEMES, angle, clamp, css, dot, gray, niceStep, rim, tidy} from '/common.js'
import {Chart} from '/chart.js'
import {Flat, MARK_SIZE} from '/flat.js'

// How long shapes take to move to where they belong, in milliseconds
const DURATION = 900
// How much room the title takes at the top
const TITLE = 56
// How many triangles are looked at together to find those that a ray gets to
const BUNDLE = 16
// How many of those bundles are first looked at together
const BATCH = 32

// Browsers smooth edges with only a few samples for each pixel, and not at all where a shader decides what to leave out. So
// what is still is drawn this many times, a fraction of a pixel apart, and averaged. With up to 8, sums are always exact, as
// they are whole numbers that fit in half floats.
const PASSES = 8
const SHIFTS = [[0, 0], [1, -3], [-1, 3], [-3, -1], [3, 2], [-2, -4], [2, 1], [-4, -2]].map(s => s.map(v => v / 8))

const same = (a, b) => a.length === b.length && a.every((v, i) => v === b[i])
// Put two empty bits in front of each of the 10 bits of a number
const spread = n => {
  let v = n & 0x3ff
  v = (v | v << 16) & 0x30000ff
  v = (v | v << 8) & 0x300f00f
  v = (v | v << 4) & 0x30c30c3
  return (v | v << 2) & 0x9249249
}
const blend = (a, b, t) => b.map((v, i) => a[i] + (v - a[i]) * t)

// Every value that is fed to a shader is fed twice, where it was and where it will be. What a shader sees under the name
// of the value is somewhere in between.

const SOLID = {
  attributes: [['position', 3], ['color', 3]],
  vertex: `
    uniform mat4 camera;
    uniform float size;
    out vec3 where, paint;
    void main() {
      where = position;
      paint = color;
      gl_Position = camera * vec4(position, 1.0);
      gl_PointSize = size;
    }`,
  fragment: `
    in vec3 where, paint;
    uniform vec4 cut, tint;
    uniform vec3 eye;
    uniform float alpha, shade, size;
    out vec4 result;
    void main() {
      if (dot(where, cut.xyz) > cut.w) discard;
      if (size > 0.0 && length(gl_PointCoord - 0.5) > 0.5) discard;
      vec3 c = mix(paint, tint.rgb, tint.a);
      if (shade > 0.0) {
        vec3 n = cross(dFdx(where), dFdy(where));
        float len = length(n);
        float facing = len > 0.0 ? abs(dot(n / len, normalize(eye - where))) : 1.0;
        c *= mix(1.0, mix(0.75, 1.0, facing), shade);
      }
      result = vec4(c * alpha, alpha);
    }`
}

// What is behind a CIE diagram. Colors are given as light, as only light is in between when it is mixed. Every pixel is then
// made as bright as the display can.
const LIGHT = {
  attributes: [['position', 3], ['color', 3]],
  vertex: `
    uniform mat4 camera;
    out vec3 paint;
    void main() {
      paint = color;
      gl_Position = camera * vec4(position, 1.0);
    }`,
  fragment: `
    in vec3 paint;
    uniform vec4 tint;
    uniform float alpha, steps;
    uniform highp sampler3D table;
    out vec4 result;
    void main() {
      vec3 c = max(paint, 0.0);
      c /= max(max(c.r, c.g), max(c.b, 1e-9));
      if (steps > 0.0) c = clamp(texture(table, (c * (steps - 1.0) + 0.5) / steps).rgb, 0.0, 1.0);
      c = mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
      result = vec4(mix(c, tint.rgb, tint.a) * alpha, alpha);
    }`
}

// WebGL only has hairlines, so every segment is a rectangle that faces the screen
const LINE = {
  attributes: [['from', 3], ['fromColor', 3], ['to', 3], ['toColor', 3]],
  instanced: true,
  vertex: `
    uniform mat4 camera;
    uniform vec2 viewport;
    uniform float width, round;
    out vec3 where, paint;
    flat out vec2 a, b;
    const vec2 corners[6] = vec2[6](
      vec2(0, -1), vec2(1, -1), vec2(1, 1), vec2(0, -1), vec2(1, 1), vec2(0, 1)
    );
    void main() {
      vec4 p = camera * vec4(from, 1.0);
      vec4 q = camera * vec4(to, 1.0);
      vec3 start = from;
      vec3 end = to;
      // Shorten lines that go behind the camera
      const float near = 0.1;
      if (p.w < near && q.w < near) {
        gl_Position = vec4(2, 2, 2, 1);
        return;
      }
      if (p.w < near) {
        float t = (near - p.w) / (q.w - p.w);
        p = mix(p, q, t);
        start = mix(from, to, t);
      } else if (q.w < near) {
        float t = (near - q.w) / (p.w - q.w);
        q = mix(q, p, t);
        end = mix(to, from, t);
      }
      a = (p.xy / p.w * 0.5 + 0.5) * viewport;
      b = (q.xy / q.w * 0.5 + 0.5) * viewport;
      vec2 along = b - a;
      float len = length(along);
      along = len > 1e-4 ? along / len : vec2(1, 0);
      vec2 corner = corners[gl_VertexID];
      vec2 place = mix(a, b, corner.x) + along * (corner.x * 2.0 - 1.0) * width * 0.5 * round;
      place += vec2(-along.y, along.x) * corner.y * width * 0.5;
      where = mix(start, end, corner.x);
      paint = mix(fromColor, toColor, corner.x);
      // Float slightly in front of whatever it lies on
      float depth = mix(p.z / p.w, q.z / q.w, corner.x) - 0.0002;
      gl_Position = vec4(place / viewport * 2.0 - 1.0, depth, 1.0);
    }`,
  fragment: `
    in vec3 where, paint;
    flat in vec2 a, b;
    uniform vec4 cut, tint;
    uniform float alpha, width, round;
    out vec4 result;
    void main() {
      if (dot(where, cut.xyz) > cut.w) discard;
      if (round > 0.0) {
        // Only the ends need to be made round, the sides are already straight, and are smoother if left alone
        vec2 ab = b - a;
        float t = dot(gl_FragCoord.xy - a, ab) / max(dot(ab, ab), 1e-6);
        if ((t < 0.0 || t > 1.0) && distance(gl_FragCoord.xy, a + ab * clamp(t, 0.0, 1.0)) > width * 0.5) discard;
      }
      result = vec4(mix(paint, tint.rgb, tint.a) * alpha, alpha);
    }`
}

// What marks can look like. Shaders know them by where they are in here.
const SHAPES = ['circle', 'hollow', 'diamond', 'pentagon']

const MARK = {
  attributes: [['position', 3], ['color', 3], ['diameter', 1], ['shape', 1], ['edge', 3]],
  vertex: `
    uniform mat4 camera;
    uniform float px;
    out vec3 paint;
    flat out float span, dots;
    flat out int kind;
    flat out vec3 around;
    void main() {
      paint = color;
      around = edge;
      dots = px;
      kind = int(shape + 0.5);
      // Those with corners have to be larger to cover as much as a circle, and so look the same size
      span = diameter * (kind == 2 ? 1.253 : kind == 3 ? 1.149 : 1.0);
      gl_Position = camera * vec4(position, 1.0);
      gl_Position.z -= 0.0006 * gl_Position.w;
      gl_PointSize = span * px;
    }`,
  fragment: `
    in vec3 paint;
    flat in float span, dots;
    flat in int kind;
    flat in vec3 around;
    uniform float alpha, bold;
    out vec4 result;
    void main() {
      // Distance from the edge
      vec2 at = gl_PointCoord - 0.5;
      float side = abs(at.x), d = 0.5 - length(at);
      if (kind == 2) d = (0.5 - side - abs(at.y)) * 0.7071;
      // The bottom, the lower sides, and the upper ones
      if (kind == 3) d = 0.4045 - max(at.y, max(side * 0.9511 + at.y * 0.309, side * 0.5878 - at.y * 0.809));
      d *= span;
      float ring = kind == 1 ? 1.0 : 0.0;
      // How far past a distance this is, being in between for the one pixel that it goes through
      #define PAST(at) clamp((d - (at)) * dots + 0.5, 0.0, 1.0)
      float cover = PAST(0.0) * (1.0 - ring * PAST(4.2 * bold));
      if (cover <= 0.0) discard;
      // Outline markers so they stand out against similar colors
      vec3 c = mix(around, paint, PAST(bold));
      c = mix(c, around, ring * PAST(3.4 * bold));
      result = vec4(c, 1.0) * alpha * cover;
    }`
}

// Covers everything with a picture, multiplied by something
const PICTURE = {
  attributes: [],
  vertex: `
    void main() {
      gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0);
    }`,
  fragment: `
    uniform highp sampler2D picture;
    uniform float factor;
    out vec4 result;
    void main() {
      result = texelFetch(picture, ivec2(gl_FragCoord.xy), 0) * factor;
    }`
}

// A cube split into tetrahedra around one of its diagonals
const TETRAHEDRA = [[0, 1, 3, 7], [0, 3, 2, 7], [0, 2, 6, 7], [0, 6, 4, 7], [0, 4, 5, 7], [0, 5, 1, 7]]

// Whether a gamut is filled in where it is cut
// How much room there is in 3D between what can be plotted and the grid and walls around it
const PADDING = 0.08

export const faced = ({type, style, face}) => type === 'slice' || style === 'solid' || (style === 'wire' && face)

export class Renderer {
  constructor(under, canvas, over) {
    // Labels that belong to the axes are underneath the model, and those that belong to colors are on top
    this.canvas = canvas
    this.under = under
    this.over = over
    const gl = canvas.getContext('webgl2', {antialias: true, alpha: true, stencil: true, preserveDrawingBuffer: true})
    if (!gl) {
      throw new Error('WebGL 2 is not available in this browser')
    }
    this.gl = gl
    this.programs = {
      solid: this.compile(SOLID),
      line: this.compile(LINE),
      mark: this.compile(MARK),
      picture: this.compile(PICTURE),
      light: this.compile(LIGHT)
    }
    // Averaging needs more precision than a screen has
    this.smooths = Boolean(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'))
    this.passes = 0
    // How large the table of a filter is, if there is one
    this.steps = 0
    this.average = null
    this.shift = [0, 0]
    this.topologies = new Map()
    this.solids = []
    this.slices = []
    this.lines = []
    this.scene = null
    this.fit = null
    this.view = null
    this.marks = this.buffer('mark')
    this.markSets = []
    this.names = []
    // What is written below everything else, and how much room that takes
    this.scores = []
    this.foot = 0
    this.target = {to: [0, 0, 0], was: null}
    this.start = 0
    this.moving = false
    this.paper = null
    // Triangles grouped by where they are, by the places of their corners
    this.bundles = new WeakMap()
    this.sheet = new Flat(this)
    this.graph = new Chart(this)
  }

  // ---- WebGL ----

  compile({attributes, vertex, fragment, instanced = false}) {
    const {gl} = this
    const program = gl.createProgram()
    const types = {1: 'float', 3: 'vec3'}
    const inputs = attributes.map(([name, size]) => `in ${types[size]} old_${name}, new_${name};`)
    const mixes = attributes.map(([name, size]) => `${types[size]} ${name} = mix(old_${name}, new_${name}, morph);`)
    const main = 'void main() {'
    const moving = [...inputs, 'uniform float morph;', vertex.replace(main, [main, ...mixes].join('\n'))].join('\n')
    for (const [type, text] of [[gl.VERTEX_SHADER, moving], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(type)
      gl.shaderSource(shader, `#version 300 es\nprecision highp float;\n${text}`)
      gl.compileShader(shader)
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
        throw new Error(gl.getShaderInfoLog(shader))
      }
      gl.attachShader(program, shader)
    }
    attributes.forEach(([name], i) => {
      gl.bindAttribLocation(program, i, `new_${name}`)
      gl.bindAttribLocation(program, i + attributes.length, `old_${name}`)
    })
    gl.linkProgram(program)
    if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
      throw new Error(gl.getProgramInfoLog(program))
    }
    const uniforms = {}
    for (let i = 0; i < gl.getProgramParameter(program, gl.ACTIVE_UNIFORMS); i++) {
      const {name} = gl.getActiveUniform(program, i)
      uniforms[name] = gl.getUniformLocation(program, name)
    }
    const stride = attributes.reduce((sum, [, size]) => sum + size, 0)
    return {program, uniforms, attributes, instanced, stride}
  }

  buffer(kind, data = null, was = null) {
    // Values that are fed to one of the programs, and optionally, the values that they are coming from
    const {gl} = this
    const target = {kind, vao: gl.createVertexArray(), buffer: gl.createBuffer(), old: null, count: 0}
    this.connect(target, 0, target.buffer)
    this.connect(target, 1, target.buffer)
    if (data) {
      this.upload(target, data, was)
    }
    return target
  }

  connect(target, set, buffer) {
    const {gl} = this
    const {attributes, instanced, stride} = this.programs[target.kind]
    gl.bindVertexArray(target.vao)
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer)
    let offset = 0
    attributes.forEach(([, size], i) => {
      const at = i + set * attributes.length
      gl.enableVertexAttribArray(at)
      gl.vertexAttribPointer(at, size, gl.FLOAT, false, stride * 4, offset * 4)
      gl.vertexAttribDivisor(at, instanced ? 1 : 0)
      offset += size
    })
    gl.bindVertexArray(null)
  }

  upload(target, data, was = null) {
    const {gl} = this
    this.still(target)
    const values = data instanceof Float32Array ? data : new Float32Array(data)
    gl.bindBuffer(gl.ARRAY_BUFFER, target.buffer)
    gl.bufferData(gl.ARRAY_BUFFER, values, gl.DYNAMIC_DRAW)
    target.count = values.length / this.programs[target.kind].stride
    if (was) {
      target.old = gl.createBuffer()
      gl.bindBuffer(gl.ARRAY_BUFFER, target.old)
      gl.bufferData(gl.ARRAY_BUFFER, was, gl.STATIC_DRAW)
      this.connect(target, 1, target.old)
    }
  }

  still(target) {
    // Without anywhere to come from, a target is simply where it belongs
    if (target.old) {
      this.connect(target, 1, target.buffer)
      this.gl.deleteBuffer(target.old)
      target.old = null
    }
  }

  release(target) {
    this.still(target)
    this.gl.deleteVertexArray(target.vao)
    this.gl.deleteBuffer(target.buffer)
  }

  topology([H, R, L], shell) {
    // How the points of a lattice connect

    const key = `${H}|${R}|${L}|${shell}`
    if (this.topologies.has(key)) {
      return this.topologies.get(key)
    }
    const at = (h, r, l) => ((h % H) * (R + 1) + r) * (L + 1) + l
    const faces = []
    const wire = []
    const quad = (a, b, c, d) => faces.push(a, b, c, a, c, d)
    // Draw the same number of wires no matter how fine the lattice is
    const [hueStep, lightStep, radiusStep] = [H / 24, L / 10, R / 4]
    for (let h = 0; h < H; h++) {
      const upright = h % hueStep === 0
      for (let l = 0; l < L; l++) {
        quad(at(h, R, l), at(h + 1, R, l), at(h + 1, R, l + 1), at(h, R, l + 1))
        if (shell) {
          quad(at(h, 0, l), at(h, 0, l + 1), at(h + 1, 0, l + 1), at(h + 1, 0, l))
        }
        if (upright) {
          wire.push(at(h, R, l), at(h, R, l + 1))
        }
      }
      for (let r = 0; r < R; r++) {
        quad(at(h, r, 0), at(h + 1, r, 0), at(h + 1, r + 1, 0), at(h, r + 1, 0))
        quad(at(h, r, L), at(h, r + 1, L), at(h + 1, r + 1, L), at(h + 1, r, L))
        if (upright) {
          wire.push(at(h, r, 0), at(h, r + 1, 0), at(h, r, L), at(h, r + 1, L))
        }
      }
      for (let l = 0; l <= L; l += lightStep) {
        wire.push(at(h, R, l), at(h + 1, R, l))
      }
      for (let r = radiusStep; r < R; r += radiusStep) {
        wire.push(at(h, r, 0), at(h + 1, r, 0), at(h, r, L), at(h + 1, r, L))
      }
    }
    return this.connected(key, {at, faces, wire})
  }

  globe([H, R, L]) {
    // The same for a ball, where everything meets at the top and bottom, so it is already closed there

    const key = `${H}|${R}|${L}|globe`
    if (this.topologies.has(key)) {
      return this.topologies.get(key)
    }
    const at = (h, r, l) => ((h % H) * (R + 1) + r) * (L + 1) + l
    const faces = []
    const wire = []
    const even = (count, size) => new Set(Array.from({length: count}, (_, i) => Math.round(i * size / count)))
    const [upright, level] = [even(12, H), even(8, L)]
    for (let h = 0; h < H; h++) {
      for (let l = 0; l < L; l++) {
        const [a, b, c, d] = [at(h, R, l), at(h + 1, R, l), at(h + 1, R, l + 1), at(h, R, l + 1)]
        faces.push(a, b, c, a, c, d)
        if (upright.has(h)) {
          wire.push(a, d)
        }
        if (l && level.has(l)) {
          wire.push(a, b)
        }
      }
    }
    return this.connected(key, {at, faces, wire})
  }

  connected(key, {at, faces, wire}) {
    // Remember how points connect
    const {gl} = this
    const elements = gl.createBuffer()
    gl.bindVertexArray(null)
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, elements)
    gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint32Array(faces), gl.STATIC_DRAW)
    const result = {at, faces: new Uint32Array(faces), wire, elements, surface: [...new Set(faces)]}
    this.topologies.set(key, result)
    return result
  }

  sift(table) {
    // Take on a table that light is filtered with
    const {gl} = this
    this.steps = table ? table.steps : 0
    if (!table) {
      return
    }
    const {steps, values} = table
    const texels = new Float32Array(steps ** 3 * 4)
    for (let i = 0; i < values.length / 3; i++) {
      texels.set([values[i * 3], values[i * 3 + 1], values[i * 3 + 2], 1], i * 4)
    }
    this.table = this.table || gl.createTexture()
    gl.activeTexture(gl.TEXTURE1)
    gl.bindTexture(gl.TEXTURE_3D, this.table)
    gl.texImage3D(gl.TEXTURE_3D, 0, gl.RGBA16F, steps, steps, steps, 0, gl.RGBA, gl.FLOAT, texels)
    for (const name of ['WRAP_S', 'WRAP_T', 'WRAP_R']) {
      gl.texParameteri(gl.TEXTURE_3D, gl[`TEXTURE_${name}`], gl.CLAMP_TO_EDGE)
    }
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_MIN_FILTER, gl.LINEAR)
    gl.texParameteri(gl.TEXTURE_3D, gl.TEXTURE_MAG_FILTER, gl.LINEAR)
    gl.activeTexture(gl.TEXTURE0)
  }

  // ---- Fitting everything in ----

  update({scene, layout, detail, models, plots, diagram, table = null, chart = null, background, focus, keys = [], animate = false}) {
    // Take on a scene. Models are given in the same order as the layers, with nothing for those that have none. Keys, one
    // for each layer, tell which layers are the same as before, and if animated, those move from where they were.

    const before = {solids: this.solids, slices: this.slices, lines: this.lines, marks: this.markSets, target: this.target}
    const t = this.progress()
    this.scene = scene
    this.layout = layout
    this.diagram = diagram && {...diagram, regions: plots.flatMap(p => p.regions.map(r => ({...r, thick: p.thickness, casing: p.casing}))), notes: plots.flatMap(p => p.notes)}
    // What line has which meaning, if there are several. Charts have their own.
    this.keys = plots.flatMap(({keys: own = [], casing}) => own.map(k => ({...k, casing})))
    this.scores = plots.map(p => p.scores).filter(Boolean)
    this.chart = chart
    this.sift(table)
    this.background = background

    const shown = scene.layers.flatMap((layer, i) => {
      const {tint, thickness: thick, slice: at} = plots[i]
      // Most layers have a single solid, or none, and others have one for each surface
      const given = [models[i]].flat()
      return given.filter(Boolean).map((model, n) => {
        const {grid} = model
        const topology = grid ? this.globe(grid) : this.topology(detail, layout.shell)
        const key = grid ? `${keys[i]}|surface|${n}` : keys[i]
        return {layer, model, tint, thick, at, topology, key, detail: grid || detail}
      })
    })
    // All the colors of a slice, mapped
    this.fields = plots.map((p, i) => p.field && {...p.field, layer: scene.layers[i]}).filter(Boolean)
    const points = plots.flatMap(
      p => [...p.marks.map(m => m.point), ...p.lines.flatMap(l => l.points), ...p.field?.corners || []]
    )
    this.fit = this.measure(shown, points)

    const shapes = shown.map(({layer, model, tint, thick, key, at, topology, detail: grid}) => {
      const position = this.pose(model.position)
      const volume = this.volume(position, topology.faces)
      return {
        layer,
        tint,
        thick,
        key,
        at,
        position,
        volume,
        topology,
        detail: grid,
        round: Boolean(model.grid),
        color: model.color,
        full: model.full,
        size: Math.abs(volume)
      }
    })
    // A slice is all that is shown of what it is cut out of
    const solids = shapes.filter(s => !s.at)
    const slices = shapes.filter(s => s.at)
    const lines = plots.flatMap((p, i) => p.lines.map((l, n) => {
      const at = l.points.map(q => this.toScene(q))
      const data = []
      for (let k = 1; k < at.length; k++) {
        data.push(...at[k - 1], ...l.points[k - 1].slice(3), ...at[k], ...l.points[k].slice(3))
      }
      return {key: `${keys[i]}|${n}`, data: new Float32Array(data), width: l.width, thick: p.thickness, casing: p.casing, plain: l.plain, tint: l.tint}
    }))
    const marks = plots.map((p, i) => ({
      key: keys[i],
      data: new Float32Array(p.marks.flatMap(
        m => [...this.toScene(m.point), ...m.point.slice(3), m.size, SHAPES.indexOf(m.shape), ...p.edge || rim(m.point.slice(3), scene.display)]
      ))
    }))
    this.target = {to: focus ? this.toScene(focus) : [0, 0, 0], was: null}

    if (animate) {
      this.depart(before, {solids, lines, marks, target: this.target}, t)
    }
    this.moving = [...solids, ...lines, ...marks, this.target].some(m => m.was)

    // Just like a cut, a slice isn't there until what it belongs to is where it should be
    const known = [...before.slices, ...before.solids]
    for (const s of slices) {
      const found = this.moving && known.find(o => same(o.position, s.position))
      s.waits = this.moving && (!found || Boolean(found.was || found.waits))
    }

    before.solids.forEach(s => ['mesh', 'wire', 'cap', 'contour'].forEach(n => this.release(s[n])))
    before.slices.forEach(s => ['cap', 'contour'].forEach(n => this.release(s[n])))
    before.lines.forEach(l => this.release(l.buffer))
    for (const s of solids) {
      const {was, topology} = s
      const wire = (p, c) => s.layer.style === 'wire' ? this.segments(topology.wire, p, c) : new Float32Array(0)
      s.mesh = this.buffer('solid', this.weave(s.position, s.color), was && this.weave(was.position, was.color))
      s.wire = this.buffer('line', wire(s.position, s.color), was && wire(was.position, was.color))
      s.cap = this.buffer('solid')
      s.contour = this.buffer('line')
      s.capData = null
      s.cutKey = ''
    }
    for (const s of slices) {
      s.cap = this.buffer('solid')
      s.contour = this.buffer('line')
      s.capData = null
      this.open(s, this.plane(s.at))
      s.center = this.center(s.capData)
    }
    lines.forEach(l => { l.buffer = this.buffer('line', l.data, l.was) })
    const join = get => new Float32Array(marks.flatMap(m => [...get(m)]))
    this.upload(this.marks, join(m => m.data), marks.some(m => m.was) ? join(m => m.was || m.data) : null)

    this.solids = solids
    this.slices = slices.sort((a, b) => b.size - a.size)
    this.lines = lines
    this.markSets = marks
    // The largest is first
    this.bySize = [...solids].sort((a, b) => b.size - a.size)
    this.names = plots.flatMap(
      (p, i) => p.marks.map((m, n) => ({text: m.label, set: marks[i], at: n * MARK_SIZE, size: m.size})).filter(m => m.text)
    )
    // Lines are named right where they are, instead of next to it
    this.names.push(...plots.flatMap(p => p.labels.map(({text, point}) => (
      {text, set: {data: new Float32Array(this.toScene(point))}, at: 0, size: 0, middle: true}
    ))))
    this.flat.reset()
  }

  get flat() {
    // What draws everything that is flat
    return this.chart ? this.graph : this.sheet
  }

  get is2D() {
    // Whether it is flat, CIE diagrams are as well
    return Boolean(this.scene) && this.scene.view !== '3d'
  }

  // ---- Moving ----

  progress() {
    // How far everything has moved, starting and stopping gently
    const t = this.moving ? clamp((performance.now() - this.start) / DURATION, 0, 1) : 1
    return t < 0.5 ? 4 * t ** 3 : 1 - (2 - 2 * t) ** 3 / 2
  }

  depart(before, after, t) {
    // Decide where everything comes from, `t` being how far along things were if they were already moving

    const now = (m, name) => m.was ? blend(name ? m.was[name] : m.was, name ? m[name] : m.data, t) : name ? m[name] : m.data
    const match = (m, list) => list.find(o => o.key === m.key)
    const pairs = []
    for (const s of after.solids) {
      const found = match(s, before.solids)
      // Something new grows out of what is already there
      const from = found || before.solids[0]
      if (!from) {
        pairs.push([s, null, {position: s.position.map(v => v * 0.02), color: s.color}])
      } else if (from.position.length === s.position.length && (from.full || s.layer.style !== 'cloud')) {
        pairs.push([s, found, null, from])
      }
    }
    const settled = pairs.every(([s, found]) => found && same(s.position, found.position)) &&
      [[after.lines, before.lines], [after.marks, before.marks]].every(([list, old]) => list.every(m => {
        const found = match(m, old)
        return !found || found.data.length !== m.data.length || same(m.data, found.data)
      })) && same(after.target.to, before.target.to)

    // If nothing is headed anywhere else, let anything that is already on its way carry on
    const flat = [[after.lines, before.lines], [after.marks, before.marks]]
    for (const [s, found, given, from] of pairs) {
      const was = settled ? found.was :
        given || {position: now(from, 'position'), color: now(from, 'color')}
      s.was = was && !(same(was.position, s.position) && same(was.color, s.color)) ? was : null
    }
    for (const [list, old] of flat) {
      for (const m of list) {
        const found = match(m, old)
        const was = found && found.data.length === m.data.length ? settled ? found.was : now(found) : null
        m.was = was && !same(was, m.data) ? was : null
      }
    }
    const {to, was} = before.target
    const from = settled ? was : was ? blend(was, to, t) : to
    after.target.was = from && !same(from, after.target.to) ? from : null
    if (!settled) {
      this.start = performance.now()
    }
  }

  settle() {
    // Put everything where it belongs

    if (this.moving) {
      this.moving = false
      this.solids.forEach(s => {
        s.was = null
        this.still(s.mesh)
        this.still(s.wire)
      })
      this.slices.forEach(s => { s.waits = false })
      this.lines.forEach(l => {
        l.was = null
        this.still(l.buffer)
      })
      this.markSets.forEach(m => { m.was = null })
      this.still(this.marks)
      this.target.was = null
    }
  }

  weave(position, color) {
    const count = position.length / 3
    const data = new Float32Array(count * 6)
    for (let i = 0; i < count; i++) {
      for (let d = 0; d < 3; d++) {
        data[i * 6 + d] = position[i * 3 + d]
        data[i * 6 + 3 + d] = color[i * 3 + d]
      }
    }
    return data
  }

  segments(pairs, position, color) {
    const data = new Float32Array(pairs.length * 6)
    pairs.forEach((p, i) => {
      for (let d = 0; d < 3; d++) {
        data[i * 6 + d] = position[p * 3 + d]
        data[i * 6 + 3 + d] = color[p * 3 + d]
      }
    })
    return data
  }

  measure(shapes, points) {
    // Decide how the units of the color space fit into the scene

    const {kind} = this.layout
    let clipped = false
    const values = [[], [], [], []]
    for (const {model: {position}, topology} of shapes) {
      for (const i of topology.surface) {
        const p = AXES.map(d => position[i * 3 + d])
        p.forEach((v, d) => values[d].push(v))
        values[3].push(Math.hypot(p[0], p[1]))
      }
    }
    // Some spaces shoot off toward infinity for a few colors, so don't let those shrink all the others to a speck
    const bounds = (list, d) => {
      const plotted = points.map(p => d < 3 ? p[d] : Math.hypot(p[0], p[1]))
      let [min, max] = [Infinity, -Infinity]
      if (list.length) {
        const sorted = new Float32Array(list).sort()
        const count = sorted.length
        const [a, b] = [sorted[Math.floor(count * 0.02)], sorted[Math.floor(count * 0.98)]]
        const span = b - a
        ;[min, max] = [sorted[0], sorted[count - 1]]
        if (a - min > span) {
          min = a - span * 0.2
          clipped = true
        }
        if (max - b > span) {
          max = b + span * 0.2
          clipped = true
        }
      }
      for (const v of plotted) {
        min = Math.min(min, v)
        max = Math.max(max, v)
      }
      if (min > max) {
        return [0, 1]
      }
      // Lone colors still need some room around them
      return max - min > 1e-6 ? [min, max] : [min - 0.5, max + 0.5]
    }

    const lo = [0, 0, 0]
    const hi = [0, 0, 0]
    ;[lo[2], hi[2]] = bounds(values[2], 2)
    if (kind === 'polar') {
      hi[0] = hi[1] = Math.max(1e-6, bounds(values[3], 3)[1])
      lo[0] = lo[1] = -hi[0]
    } else {
      [lo[0], hi[0]] = bounds(values[0], 0)
      ;[lo[1], hi[1]] = bounds(values[1], 1)
      if (kind === 'lab' && !(this.scene.view === '3d' && this.scene.proportions === 'cube')) {
        // Hues are only where they should be if both have the same scale
        const reach = Math.max(...[...lo.slice(0, 2), ...hi.slice(0, 2)].map(Math.abs))
        lo[0] = lo[1] = -reach
        hi[0] = hi[1] = reach
      }
    }
    const steps = lo.map((v, d) => {
      const step = niceStep(hi[d] - v, d < 2 && kind !== 'rect' ? 8 : 5)
      // Land on whole steps, ignoring slight overshoot
      lo[d] = Math.floor(v / step + 0.02) * step
      hi[d] = Math.ceil(hi[d] / step - 0.02) * step
      return step
    })
    const spans = lo.map((v, d) => hi[d] - v)
    // Padding is part of the size, so that everything still fits
    const room = this.scene.view === '3d' ? PADDING : 0
    const flat = (kind === 'polar' ? 2 : 1.65) - room * 2
    let scale = spans.map((s, d) => (d < 2 ? flat : 1.6 - room) / s)
    if (this.scene.proportions === 'true') {
      const even = Math.min(...spans.map(s => flat / s))
      scale = [even, even, even]
    }
    return {clipped, kind, lo, hi, steps, scale, mid: lo.map((v, d) => (v + hi[d]) / 2)}
  }

  along(v, d) {
    return (v - this.fit.mid[d]) * this.fit.scale[d]
  }

  toScene(p) {
    return AXES.map(d => this.along(p[d], d))
  }

  fromScene(p) {
    return AXES.map(d => p[d] / this.fit.scale[d] + this.fit.mid[d])
  }

  pose(position) {
    // Place a solid in the scene, holding any stray points at its edge

    const {fit} = this
    const target = new Float32Array(position.length)
    for (let i = 0; i < target.length; i++) {
      target[i] = (position[i] - fit.mid[i % 3]) * fit.scale[i % 3]
    }
    if (fit.clipped) {
      const half = fit.lo.map((v, d) => (fit.hi[d] - v) / 2 * fit.scale[d])
      for (let i = 0; i < target.length; i += 3) {
        target[i + 2] = clamp(target[i + 2], -half[2], half[2])
        if (fit.kind === 'polar') {
          const k = Math.min(1, half[0] / Math.max(1e-9, Math.hypot(target[i], target[i + 1])))
          target[i] *= k
          target[i + 1] *= k
        } else {
          target[i] = clamp(target[i], -half[0], half[0])
          target[i + 1] = clamp(target[i + 1], -half[1], half[1])
        }
      }
    }
    return target
  }

  volume(p, faces) {
    // The sign tells which way the faces are turned
    let sum = 0
    for (let i = 0; i < faces.length; i += 3) {
      const [a, b, c] = [faces[i] * 3, faces[i + 1] * 3, faces[i + 2] * 3]
      sum += p[a] * (p[b + 1] * p[c + 2] - p[b + 2] * p[c + 1]) +
        p[a + 1] * (p[b + 2] * p[c] - p[b] * p[c + 2]) +
        p[a + 2] * (p[b] * p[c + 1] - p[b + 1] * p[c])
    }
    return sum / 6
  }

  // ---- Cutting ----

  plane({channel, at, flip} = this.scene.cut) {
    // Everything on the positive side of the plane is removed

    if (!channel) {
      return null
    }
    const {layout} = this
    const d = layout.cuts[channel]
    if (d === undefined) {
      return null
    }
    const side = flip ? -1 : 1
    if (d < 0) {
      const a = (at === null ? 0 : at) / layout.turn * TAU
      // It goes through what is neutral, which isn't in the middle if axes don't have the same scale
      const {mid, scale} = this.fit
      const [x, y] = [Math.sin(a) / scale[0], -Math.cos(a) / scale[1]]
      const k = side / Math.hypot(x, y)
      return [x * k, y * k, 0, -(Math.sin(a) * mid[0] - Math.cos(a) * mid[1]) * k]
    }
    const n = [0, 0, 0]
    n[d] = side
    return [...n, this.along(this.level(d, at), d) * side]
  }

  level(d, at = this.scene.cut.at) {
    // Where a cut across a channel is, staying slightly inside so there is always something left
    const {fit} = this
    const [lo, hi] = [fit.lo[d], fit.hi[d]]
    return clamp(at === null ? fit.mid[d] : at, lo + (hi - lo) * 0.002, hi - (hi - lo) * 0.002)
  }

  slide(key, {channel, at}) {
    // Move a slice, without having to get everything again
    const slice = this.slices.find(s => s.key === key)
    if (slice && slice.at.channel === channel && slice.at.at !== at) {
      slice.at = {...slice.at, at}
      this.open(slice, this.plane(slice.at))
      slice.center = this.center(slice.capData)
    }
  }

  center(cap) {
    // Get the middle of what fills in a cut
    const sum = [0, 0, 0]
    const count = (cap?.length || 0) / 6
    for (let i = 0; i < count; i++) {
      AXES.forEach(d => { sum[d] += cap[i * 6 + d] / count })
    }
    return sum
  }

  open(solid, cut) {
    // Close a solid where it has been cut, and outline it
    const {cap, outline} = this.slice(solid, cut, faced(solid.layer))
    if (cap) {
      solid.capData = cap
      this.upload(solid.cap, cap)
    }
    this.upload(solid.contour, outline)
  }

  slice(solid, cut, fill) {
    // Get the triangles that fill in a solid where it has been cut, if asked to, and the segments of its outline. A cut
    // is a plane, unless it has a radius, and then it is a tube.

    // This runs for every step that a cut is dragged, so it avoids creating anything that it doesn't have to

    const {position, color, detail: [H, R, L], topology: {faces}} = solid
    const [nx, ny, nz, nd] = cut
    const {radius} = cut
    const total = position.length / 3
    const side = new Float32Array(total)
    for (let i = 0, p = 0; i < total; i++, p += 3) {
      side[i] = radius === undefined ?
        position[p] * nx + position[p + 1] * ny + position[p + 2] * nz - nd :
        Math.sqrt(position[p] * position[p] + position[p + 1] * position[p + 1]) - radius
    }

    let out = new Float32Array(1 << 16)
    let size = 0
    const emit = (a, b, plain) => {
      if (size + 6 > out.length) {
        const larger = new Float32Array(out.length * 2)
        larger.set(out)
        out = larger
      }
      const t = side[a] / (side[a] - side[b])
      const p = a * 3
      const q = b * 3
      for (let d = 0; d < 3; d++) {
        out[size + d] = position[p + d] + (position[q + d] - position[p + d]) * t
        out[size + 3 + d] = plain ? 0 : color[p + d] + (color[q + d] - color[p + d]) * t
      }
      size += 6
    }

    let cap = null
    if (fill && solid.full) {
      const across = R + 1
      const up = L + 1
      const cell = new Uint32Array(8)
      const above = new Uint32Array(4)
      const below = new Uint32Array(4)
      for (let h = 0; h < H; h++) {
        const here = h * across * up
        const next = (h + 1) % H * across * up
        for (let r = 0; r < R; r++) {
          for (let l = 0; l < L; l++) {
            const a = here + r * up + l
            const b = next + r * up + l
            const first = side[a] > 0
            if (first === side[b] > 0 && first === side[a + up] > 0 && first === side[b + up] > 0 &&
                first === side[a + 1] > 0 && first === side[b + 1] > 0 &&
                first === side[a + up + 1] > 0 && first === side[b + up + 1] > 0) {
              continue
            }
            cell[0] = a
            cell[1] = b
            cell[2] = a + up
            cell[3] = b + up
            for (let k = 0; k < 4; k++) {
              cell[k + 4] = cell[k] + 1
            }
            for (const tetrahedron of TETRAHEDRA) {
              let n = 0
              let m = 0
              for (let k = 0; k < 4; k++) {
                const c = cell[tetrahedron[k]]
                if (side[c] > 0) {
                  above[n++] = c
                } else {
                  below[m++] = c
                }
              }
              if (n === 2) {
                emit(above[0], below[0])
                emit(above[0], below[1])
                emit(above[1], below[1])
                emit(above[0], below[0])
                emit(above[1], below[1])
                emit(above[1], below[0])
              } else if (n === 1) {
                emit(above[0], below[0])
                emit(above[0], below[1])
                emit(above[0], below[2])
              } else if (m === 1) {
                emit(above[0], below[0])
                emit(above[1], below[0])
                emit(above[2], below[0])
              }
            }
          }
        }
      }
      cap = out.slice(0, size)
      size = 0
    }

    for (let i = 0; i < faces.length; i += 3) {
      const a = faces[i]
      const b = faces[i + 1]
      const c = faces[i + 2]
      const [x, y, z] = [side[a] > 0, side[b] > 0, side[c] > 0]
      if (x === y && y === z) {
        continue
      }
      if (x !== y) {
        emit(a, b, true)
      }
      if (y !== z) {
        emit(b, c, true)
      }
      if (z !== x) {
        emit(c, a, true)
      }
    }
    return {cap, outline: out.slice(0, size)}
  }

  // ---- Camera ----

  look(width, height) {
    const {camera, projection} = this.scene
    const {distance} = camera
    const yaw = camera.azimuth * Math.PI / 180
    const pitch = camera.elevation * Math.PI / 180
    const flat = projection === 'orthographic'
    const back = [Math.cos(pitch) * Math.cos(yaw), Math.cos(pitch) * Math.sin(yaw), Math.sin(pitch)]
    const right = [-Math.sin(yaw), Math.cos(yaw), 0]
    const up = [
      back[1] * right[2] - back[2] * right[1],
      back[2] * right[0] - back[0] * right[2],
      back[0] * right[1] - back[1] * right[0]
    ]
    const {to, was} = this.target
    const target = was ? blend(was, to, this.morph) : to
    const eye = back.map((v, d) => v * distance + target[d])
    // Fit the scene to the narrowest side
    const tall = height - this.foot
    const sy = 3.4 * Math.min(1, width / tall) * tall / height
    const sx = sy * height / width
    const [near, far] = [0.1, 100]
    const rows = [[...right.map(v => v * sx), 0], [...up.map(v => v * sy), 0]]
    if (flat) {
      // Depth is relative to the middle of the scene
      rows.push([...back.map(v => -v / 10 * distance), 0], [0, 0, 0, distance])
    } else {
      const k = (far + near) / (far - near)
      rows.push([...back.map(v => -v * k), distance * k - 2 * far * near / (far - near)], [...back.map(v => -v), distance])
    }
    rows.forEach(r => { r[3] -= dot(r, target) })
    let lift = 0
    const raise = by => {
      lift += by
      rows[1] = rows[1].map((v, i) => v + by * rows[3][i])
    }
    // Move it up to the middle of what is left of the height
    raise(this.foot / height)
    const project = p => {
      const w = dot(rows[3], p) + rows[3][3]
      return [((dot(rows[0], p) + rows[0][3]) / w + 1) / 2 * width, (1 - (dot(rows[1], p) + rows[1][3]) / w) / 2 * height, w]
    }
    const ray = (x, y) => {
      const nx = (x / width * 2 - 1) / sx
      const ny = (1 - y / height * 2 - lift) / sy
      return flat ?
        [eye.map((v, d) => v + (right[d] * nx + up[d] * ny) * distance), back.map(v => -v)] :
        [eye, right.map((v, d) => v * nx + up[d] * ny - back[d])]
    }
    this.view = {width, height, back, right, eye: flat ? back.map(v => v * 1000) : eye, project, ray}
    if (this.scene.title && camera.elevation < 0) {
      // The grid is on top, so keep what is written around it out of the title, unless it takes more than a bit
      const highest = Math.min(...this.signs().map(({point}) => project(point))
        .filter(([, , w]) => w > 0.1)
        .map(([, y]) => y))
      raise(-clamp(TITLE - highest, 0, TITLE * 1.5) / height * 2)
    }
    const matrix = new Float32Array(16)
    rows.forEach((r, i) => r.forEach((v, j) => { matrix[j * 4 + i] = v }))
    this.view.matrix = matrix
  }

  // ---- Axes ----

  ticks(d) {
    const {lo, hi, steps} = this.fit
    const count = Math.round((hi[d] - lo[d]) / steps[d])
    return Array.from({length: count + 1}, (_, n) => Number((lo[d] + n * steps[d]).toPrecision(6)))
  }

  ground() {
    // The grid is always behind everything, which is above it when seen from below
    const {fit: {lo, hi}, scene: {camera}} = this
    return camera.elevation < 0 ? this.along(hi[2], 2) + PADDING : this.along(lo[2], 2) - PADDING
  }

  edges() {
    // Where the grid and the walls end along every axis, which is a bit further out than the last ticks
    const {lo, hi} = this.fit
    return AXES.map(d => [this.along(lo[d], d) - PADDING, this.along(hi[d], d) + PADDING])
  }

  board(alpha, line = 1.5) {
    // What plots are on, and how to draw their grid. What belongs to a theme may not suit any other background.
    const {text, back, plot} = THEMES[this.scene.theme]
    return plot && !this.background ? {fill: plot, grid: gray(back), alpha: 1, line} :
      {fill: null, grid: gray(text), alpha, line: 1}
  }

  drawGrid(pen) {
    const {fit, scene: {walls}, view: {project, back}} = this
    const z = this.ground()
    const NEAR = 0.1
    const trace = (points, joined = false) => {
      // Leave out what is behind the camera
      let last = null
      let drawing = joined
      for (const p of points) {
        const [x, y, w] = project(p)
        if (last && (w > NEAR) !== (last.w > NEAR)) {
          const t = (NEAR - last.w) / (w - last.w)
          const [cx, cy] = project(blend(last.p, p, t))
          pen[drawing ? 'lineTo' : 'moveTo'](cx, cy)
          drawing = joined || w > NEAR
        }
        if (w > NEAR) {
          pen[drawing ? 'lineTo' : 'moveTo'](x, y)
          drawing = true
        }
        last = {p, w}
      }
    }
    const sides = this.edges()
    // Walls go from the grid to the other end
    const ends = sides[2]
    const levels = this.ticks(2).map(t => this.along(t, 2))
    const lines = []
    const outlines = []
    if (fit.kind === 'polar') {
      const [, reach] = sides[0]
      const at = (a, r, h = z) => [r * Math.cos(a), r * Math.sin(a), h]
      const arc = (r, from, to, h = z) => Array.from({length: 121}, (_, k) => at(from + (to - from) * k / 120, r, h))
      const ring = r => arc(r, 0, TAU)
      lines.push(...this.ticks(0).filter(v => v > 0)
        .map(t => ring(this.along(t, 0))))
      lines.push(...Array.from({length: 12}, (_, k) => [at(0, 0), at(k / 12 * TAU, reach)]))
      outlines.push(ring(reach))
      if (walls) {
        // Half of a cylinder, on the side that is away from the camera
        const from = Math.atan2(back[1], back[0]) + TAU / 4
        const to = from + TAU / 2
        outlines.push([...arc(reach, from, to, ends[0]), ...arc(reach, to, from, ends[1]), at(from, reach, ends[0])])
        lines.push(...levels.map(h => arc(reach, from, to, h)))
        lines.push(...[from, to].map(a => ends.map(h => at(a, reach, h))))
        for (let k = Math.ceil(from / TAU * 12); k <= to / TAU * 12; k++) {
          lines.push(ends.map(h => at(k / 12 * TAU, reach, h)))
        }
      }
    } else {
      const [[x0, x1], [y0, y1]] = sides
      lines.push(...this.ticks(0).map(t => [[this.along(t, 0), y0, z], [this.along(t, 0), y1, z]]))
      lines.push(...this.ticks(1).map(t => [[x0, this.along(t, 1), z], [x1, this.along(t, 1), z]]))
      outlines.push([[x0, y0, z], [x1, y0, z], [x1, y1, z], [x0, y1, z], [x0, y0, z]])
      for (const d of walls ? [0, 1] : []) {
        // The two sides that are away from the camera
        const far = sides[d][back[d] > 0 ? 0 : 1]
        const at = (v, h) => d ? [v, far, h] : [far, v, h]
        const [a, b] = sides[1 - d]
        outlines.push([at(a, ends[0]), at(b, ends[0]), at(b, ends[1]), at(a, ends[1]), at(a, ends[0])])
        lines.push(...levels.map(h => [at(a, h), at(b, h)]))
        lines.push(...this.ticks(1 - d).map(t => ends.map(h => at(this.along(t, 1 - d), h))))
      }
    }
    const {fill, grid, alpha, line} = this.board(0.35, 2)
    pen.save()
    if (fill) {
      pen.fillStyle = fill
      for (const o of outlines) {
        pen.beginPath()
        trace(o, true)
        pen.fill()
      }
    }
    pen.strokeStyle = grid
    pen.globalAlpha = alpha
    pen.lineWidth = line
    pen.beginPath()
    lines.forEach(l => trace(l))
    pen.stroke()
    pen.restore()
  }

  signs() {
    // Everything that is written around the grid, and where

    const {fit, layout: {names, turn}, view: {back}} = this
    const z = this.ground()
    const list = []
    const write = (text, point, strong = false) => list.push({text, point, strong})
    if (fit.kind === 'polar') {
      const [, reach] = this.edges()[0]
      const ring = (a, r) => [Math.cos(a) * r, Math.sin(a) * r, z]
      for (let k = 0; k < 12; k++) {
        write(angle(k / 12 * turn, turn), ring(k / 12 * TAU, reach * 1.1))
      }
      // Name the channels on the side that faces the camera
      const a = Math.atan2(back[1], back[0])
      write(names[0], ring(a, reach * 1.27), true)
      const spoke = Math.round((a + 0.75) / (TAU / 12)) * TAU / 12
      this.ticks(0).filter(v => v > 0)
        .slice(0, -1)
        .forEach(t => write(tidy(t), ring(spoke, this.along(t, 0))))
      write(names[1], ring(spoke + 0.13, (reach - PADDING) * 0.93), true)
    } else {
      const [x, y] = this.edges()
      const near = [x, y].map((side, d) => side[back[d] > 0 ? 1 : 0])
      const out = near.map(Math.sign)
      this.ticks(0).forEach(t => write(tidy(t), [this.along(t, 0), near[1] + out[1] * 0.12, z]))
      this.ticks(1).forEach(t => write(tidy(t), [near[0] + out[0] * 0.12, this.along(t, 1), z]))
      write(names[0], [(x[0] + x[1]) / 2, near[1] + out[1] * 0.32, z], true)
      write(names[1], [near[0] + out[0] * 0.32, (y[0] + y[1]) / 2, z], true)
    }
    return list
  }

  drawAxes(pen) {
    const theme = THEMES[this.scene.theme]
    const {project, right} = this.view
    const {fit, layout: {names}, scene: {walls}} = this
    const z = this.ground()
    this.drawGrid(pen)
    pen.textAlign = 'center'
    const taken = []
    for (const {text, point, strong} of this.signs()) {
      const [x, y, w] = project(point)
      if (w > 0.1) {
        pen.font = strong ? `700 15px ${MONO}` : `12px ${MONO}`
        pen.fillStyle = gray(strong ? theme.text : theme.muted)
        pen.fillText(text, x, y)
        taken.push([x - pen.measureText(text).width / 2, x + pen.measureText(text).width / 2, y])
      }
    }

    let corner = null
    if (fit.kind === 'polar') {
      const [, reach] = this.edges()[0]
      corner = [0, 1].map(d => -right[d] * reach * (walls ? 1 : 1.2))
    } else {
      const [x, y] = this.edges()
      // The corner that is furthest left, where it can't cover the solid
      corner = x.flatMap(a => y.map(b => [a, b])).sort((a, b) => project([...a, 0])[0] - project([...b, 0])[0])[0]
    }

    const [bottom, top] = this.edges()[2]
    const [x0, y0] = project([...corner, bottom])
    const [x1, y1] = project([...corner, top])
    // Looking straight down, there is no height to label
    if (Math.hypot(x1 - x0, y1 - y0) > 60) {
      const marks = this.ticks(2).map(t => [t, ...project([...corner, this.along(t, 2)])])
      pen.strokeStyle = gray(theme.muted)
      pen.lineWidth = 1
      pen.beginPath()
      pen.moveTo(x0, y0)
      pen.lineTo(x1, y1)
      for (const [, x, y] of marks) {
        pen.moveTo(x, y)
        pen.lineTo(x - 5, y)
      }
      if (!walls) {
        // Otherwise, the edge of a wall is right there
        pen.stroke()
      }
      pen.font = `12px ${MONO}`
      pen.fillStyle = gray(theme.muted)
      pen.textAlign = 'right'
      marks.forEach(([t, x, y]) => {
        // Go past what is already there
        const {width} = pen.measureText(tidy(t))
        const other = walls && taken.find(([a, b, line]) => a < x - 5 && b > x - 13 - width && Math.abs(line - y) < 13)
        pen.fillText(tidy(t), other ? other[0] - 8 : x - 9, y)
      })
      pen.font = `700 15px ${MONO}`
      pen.fillStyle = gray(theme.text)
      pen.textAlign = 'center'
      // On the side that is away from the grid
      pen.fillText(names[2], z > 0 ? x0 : x1, z > 0 ? y0 + 16 : y1 - 16)
    }
  }

  arrange(width) {
    // Lay out scores in as many columns as there is room for. Gives how high all of it is.

    const pen = this.over.getContext('2d')
    pen.save()
    pen.font = `600 13px ${FONT}`
    const texts = this.scores.flatMap(s => s.rows.map(([name, score]) => `${name}  ${score}`))
    const wide = Math.max(...texts.map(text => pen.measureText(text).width)) + 24
    pen.restore()
    const columns = clamp(Math.floor((width - 24) / wide), 1, 3)
    let y = 12
    this.cells = this.scores.map(({title, rows}) => {
      const down = Math.ceil(rows.length / columns)
      const place = i => [24 + (i % columns) * wide, y + 20 * (1 + Math.floor(i / columns))]
      const block = {title, y, cells: rows.map((row, i) => [...row, ...place(i)])}
      y += 20 * (1 + down) + 8
      return block
    })
    return this.scores.length ? y : 0
  }

  drawScores(pen) {
    // Write scores below everything else

    const theme = THEMES[this.scene.theme]
    const above = this.view.height - this.foot
    pen.textAlign = 'left'
    for (const {title, y, cells} of this.cells) {
      pen.font = `600 13px ${FONT}`
      pen.fillStyle = gray(theme.text)
      pen.fillText(title, 24, above + y)
      for (const [name, score, x, down] of cells) {
        pen.font = `13px ${FONT}`
        pen.fillStyle = gray(theme.muted)
        pen.fillText(`${name}  `, x, above + down)
        const {width} = pen.measureText(`${name}  `)
        pen.font = `600 13px ${FONT}`
        pen.fillStyle = gray(theme.text)
        pen.fillText(score, x + width, above + down)
      }
    }
  }

  drawNames(pen) {
    // Name colors, and the scene itself

    const theme = THEMES[this.scene.theme]
    pen.lineJoin = 'round'
    pen.textAlign = 'left'
    pen.font = `600 13px ${FONT}`
    const taken = []
    const places = this.names.map(n => {
      // Follow the color as it moves
      const {data, was} = n.set
      const at = data.slice(n.at, n.at + 3)
      const spot = was ? blend(was.slice(n.at, n.at + 3), at, this.morph) : at
      return [...this.view.project(spot), n, spot]
    }).filter(([x, y, z, n]) => z > 0.1 && (!n.middle || !this.is2D || this.flat.shows(x, y)))
      // Without its color, a name would seem to belong to what is in front
      .filter(([,,,, spot]) => this.is2D || this.scene.xray || !this.covered(spot))
      .sort((a, b) => a[1] - b[1])
    for (let i = 0, k = 1; k <= places.length; k++) {
      // Those that are as good as level keep the order that they were given in
      if (k === places.length || places[k][1] - places[k - 1][1] > 4) {
        const level = places.slice(i, k)
        level.sort((a, b) => this.names.indexOf(a[3]) - this.names.indexOf(b[3]))
        places.splice(i, k - i, ...level)
        i = k
      }
    }
    for (const [spot, middle, , {text, size, middle: on}] of places) {
      // Move down until it is clear of other names. What counts as clear is less than how far it moves, as rounding could
      // otherwise leave it just short of clear, forever.
      const {width} = pen.measureText(text)
      const x = on ? spot - width / 2 - 5 : spot
      const blocks = ([left, right, line]) => left < x + width && x < right && Math.abs(line - y) < 15
      let y = middle
      for (let other = taken.find(blocks); other; other = taken.find(blocks)) {
        y = other[2] + 16
      }
      taken.push([x, x + width, y])
      pen.lineWidth = 4
      pen.strokeStyle = gray(theme.back)
      pen.strokeText(text, x + size / 2 + 5, y)
      pen.fillStyle = gray(theme.text)
      pen.fillText(text, x + size / 2 + 5, y)
    }
    if (this.scene.title) {
      pen.font = `700 20px ${FONT}`
      pen.fillStyle = gray(theme.text)
      pen.fillText(this.scene.title, 24, 34, this.view.width - 48)
    }
    this.drawScores(pen)
  }

  // ---- Rendering ----

  pen(canvas, px) {
    const pen = canvas.getContext('2d')
    pen.setTransform(px, 0, 0, px, 0, 0)
    pen.clearRect(0, 0, canvas.width / px, canvas.height / px)
    pen.textBaseline = 'middle'
    return pen
  }

  draw(width, height, px) {
    // Draw at a size, with so many real pixels for every one asked for

    const {gl, scene, fit} = this
    if (!fit) {
      return
    }
    const [w, h] = [Math.round(width * px), Math.round(height * px)]
    for (const canvas of [this.under, this.canvas, this.over]) {
      if (canvas.width !== w || canvas.height !== h) {
        canvas.width = w
        canvas.height = h
      }
    }
    if (gl.isContextLost()) {
      throw new Error('The browser lost its connection to the graphics card')
    }
    if (gl.drawingBufferWidth !== w || gl.drawingBufferHeight !== h) {
      throw new Error(`${w}x${h} is larger than this machine can draw`)
    }
    if ('drawingBufferColorSpace' in gl) {
      gl.drawingBufferColorSpace = scene.display
    }
    this.confirm(gl.drawingBufferColorSpace)
    if (this.moving && performance.now() - this.start >= DURATION) {
      this.settle()
    }
    this.morph = this.progress()
    this.foot = this.arrange(width)
    if (!this.is2D) {
      this.look(width, height)
    }

    this.paper = {w, h, px, cut: this.plane()}
    if (this.is2D) {
      this.flat.prepare(width, height)
    }
    // Charts are not drawn with shapes, so there is nothing to smooth
    this.passes = this.chart ? 0 : 1
    this.shift = SHIFTS[0]
    this.drawShapes()
    if (this.is2D) {
      this.flat.drawText(px)
    } else {
      this.drawAxes(this.pen(this.under, px))
      this.drawNames(this.pen(this.over, px))
    }
  }

  refine() {
    // Smooth what was drawn last a little more. Gives whether there is more to be done.

    const {gl, paper} = this
    if (!this.smooths || !this.passes || this.passes >= PASSES || this.moving) {
      return false
    }
    const {w, h} = paper
    if (this.average?.w !== w || this.average?.h !== h) {
      this.forget()
      const [last, sum] = [gl.RGBA8, gl.RGBA16F].map(format => {
        const texture = gl.createTexture()
        gl.bindTexture(gl.TEXTURE_2D, texture)
        gl.texStorage2D(gl.TEXTURE_2D, 1, format, w, h)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST)
        gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST)
        return texture
      })
      const frame = gl.createFramebuffer()
      gl.bindFramebuffer(gl.FRAMEBUFFER, frame)
      gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, sum, 0)
      const usable = gl.checkFramebufferStatus(gl.FRAMEBUFFER) === gl.FRAMEBUFFER_COMPLETE
      gl.bindFramebuffer(gl.FRAMEBUFFER, null)
      this.average = {w, h, last, sum, frame}
      if (!usable) {
        this.smooths = false
        this.forget()
        return false
      }
    }
    if (this.passes === 1) {
      this.collect(true)
    }
    this.shift = SHIFTS[this.passes]
    this.drawShapes()
    this.collect(false)
    this.passes++
    // Show what there is so far
    gl.disable(gl.BLEND)
    this.cover(this.average.sum, 1 / (255 * this.passes))
    return this.passes < PASSES
  }

  forget() {
    const {gl, average} = this
    if (average) {
      gl.deleteTexture(average.last)
      gl.deleteTexture(average.sum)
      gl.deleteFramebuffer(average.frame)
      this.average = null
    }
  }

  collect(first) {
    // Add what is on the canvas to the sum
    const {gl, average: {w, h, last, frame}} = this
    gl.bindTexture(gl.TEXTURE_2D, last)
    gl.copyTexSubImage2D(gl.TEXTURE_2D, 0, 0, 0, 0, 0, w, h)
    gl.bindFramebuffer(gl.FRAMEBUFFER, frame)
    if (first) {
      gl.disable(gl.BLEND)
    } else {
      gl.enable(gl.BLEND)
      gl.blendFunc(gl.ONE, gl.ONE)
    }
    this.cover(last, 255)
    gl.bindFramebuffer(gl.FRAMEBUFFER, null)
  }

  cover(texture, factor) {
    const {gl, programs: {picture: {program, uniforms}}} = this
    gl.disable(gl.DEPTH_TEST)
    gl.useProgram(program)
    gl.uniform1i(uniforms.picture, 0)
    gl.uniform1f(uniforms.factor, factor)
    gl.bindTexture(gl.TEXTURE_2D, texture)
    gl.bindVertexArray(null)
    gl.drawArrays(gl.TRIANGLES, 0, 3)
  }

  drawShapes() {
    // Draw everything but text and axes

    const {gl, scene, paper: {w, h, px, cut}} = this
    gl.viewport(0, 0, w, h)
    gl.clearColor(0, 0, 0, 0)
    gl.depthMask(true)
    gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT)
    gl.enable(gl.DEPTH_TEST)
    gl.enable(gl.BLEND)
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA)

    const {text} = THEMES[scene.theme]
    const ink = [text, text, text, 1]
    // Lines have the colors that they go through, unless they stand for something else
    const own = l => l.tint ? [...l.tint, 1] : l.plain ? ink : null
    if (this.is2D) {
      this.flat.drawShapes(h, px)
      return
    }
    const paint = (...args) => this.paint(...args)

    const solid = this.bySize.filter(s => s.layer.style === 'solid')
    const opaque = solid.filter(s => s.layer.opacity === 1)
    const clear = solid.filter(s => s.layer.opacity < 1)
    const wires = this.bySize.filter(s => s.layer.style === 'wire')
    const clouds = this.bySize.filter(s => s.layer.style === 'cloud')
    const shade = scene.shading ? 1 : 0
    const tint = s => s.tint ? [...s.tint, 1] : null

    opaque.forEach(s => paint(s.mesh, {elements: s.topology, shade, tint: tint(s)}))
    clouds.filter(s => s.layer.opacity === 1).forEach(s => paint(s.mesh, {mode: gl.POINTS, size: 2.6, tint: tint(s)}))

    if (cut) {
      const key = cut.join()
      gl.enable(gl.POLYGON_OFFSET_FILL)
      this.bySize.forEach((s, i) => {
        // It takes too long to fill in a solid for every frame, so wait until it stops
        if (s.was) {
          return
        }
        if (s.cutKey !== key) {
          s.cutKey = key
          this.open(s, cut)
        }
        // Every cut is on the same plane, so stack them with the smallest on top
        gl.polygonOffset(-i, -i * 2)
        paint(s.cap, {clip: false, tint: tint(s), alpha: s.layer.opacity === 1 ? 1 : 0.5 + s.layer.opacity / 2, write: true})
      })
      gl.disable(gl.POLYGON_OFFSET_FILL)
      // The face of a solid is enough when it is the only one, but wires don't have a face
      const outlined = this.solids.length > 1 ? ['solid', 'wire'] : ['wire']
      this.bySize.filter(s => outlined.includes(s.layer.style) && !s.was).forEach(
        s => paint(s.contour, {line: 1.5 * s.thick, clip: false, tint: ink})
      )
    }

    this.drawSlices(paint, tint, ink)

    if (scene.xray) {
      // What is plotted can be seen through solids, but only faintly
      gl.enable(gl.STENCIL_TEST)
      gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR)
      gl.stencilFunc(gl.EQUAL, 0, 0xff)
      for (const l of this.lines) {
        // Pieces of a line overlap, so only allow a pixel to be drawn on once
        gl.clear(gl.STENCIL_BUFFER_BIT)
        paint(l.buffer, {line: l.width * l.thick, round: 1, clip: false, hidden: true, alpha: 0.4, tint: own(l)})
      }
      gl.disable(gl.STENCIL_TEST)
      paint(this.marks, {mode: gl.POINTS, hidden: true, alpha: 0.45})
    }
    this.lines.forEach(l => paint(l.buffer, {line: l.width * l.thick, round: 1, clip: false, tint: own(l)}))
    paint(this.marks, {mode: gl.POINTS})
    this.drawClouds(clouds.filter(s => s.layer.opacity > 0 && s.layer.opacity < 1).reverse(), paint, tint)

    // Draw what is seen through from back to front
    gl.enable(gl.CULL_FACE)
    const halves = (list, inside) => list.forEach(s => {
      gl.cullFace((s.volume > 0) === inside ? gl.FRONT : gl.BACK)
      paint(s.mesh, {elements: s.topology, shade, alpha: s.layer.opacity, write: false, tint: tint(s)})
    })
    // Gamuts are around each other, and around surfaces, which are next to each other, or around the same color
    const around = clear.filter(s => !s.round)
    halves(around, true)
    for (const list of this.nested(clear.filter(s => s.round))) {
      halves(list, true)
      halves([...list].reverse(), false)
    }
    halves([...around].reverse(), false)
    gl.disable(gl.CULL_FACE)

    for (const s of wires) {
      const look = {line: s.thick, tint: tint(s) || [text, text, text, 0.35]}
      if (scene.xray) {
        paint(s.wire, {...look, alpha: 0.12 * s.layer.opacity, hidden: true})
      }
      paint(s.wire, {...look, alpha: 0.6 * s.layer.opacity, write: false})
      paint(s.mesh, {elements: s.topology, alpha: 0.06 * s.layer.opacity, write: false, tint: tint(s)})
    }
    gl.bindVertexArray(null)
    gl.depthMask(true)
  }

  nested(surfaces) {
    // Group surfaces by the color that they are around, from back to front, with the largest of each first
    const {back} = this.view
    const groups = new Map()
    for (const s of surfaces) {
      // The first point of the lattice is in the middle
      const middle = s.position.slice(0, 3)
      const key = middle.join()
      if (!groups.has(key)) {
        groups.set(key, {depth: dot(back, middle), list: []})
      }
      groups.get(key).list.push(s)
    }
    return [...groups.values()].sort((a, b) => a.depth - b.depth).map(g => g.list)
  }

  drawClouds(clouds, paint, tint) {
    // Draw points that can be seen through, with the smallest cloud first

    const {gl} = this
    for (const s of clouds) {
      // There are so many points that all of them together would still be solid, so only have those in front
      const look = {mode: gl.POINTS, size: 2.6, tint: tint(s), alpha: s.layer.opacity}
      gl.colorMask(false, false, false, false)
      paint(s.mesh, {...look, write: true})
      gl.colorMask(true, true, true, true)
      // Several can be in the same place
      gl.clear(gl.STENCIL_BUFFER_BIT)
      gl.enable(gl.STENCIL_TEST)
      paint(s.mesh, look)
      gl.disable(gl.STENCIL_TEST)
    }
  }

  drawSlices(paint, tint, ink) {
    // Draw what is inside of everything else, which the cut of the scene has nothing to do with

    const {gl, view: {back}} = this
    const shown = this.slices.filter(s => !s.waits)
    const depth = s => dot(back, s.center)
    // Those that can be seen through are last, from back to front
    const clear = shown.filter(s => s.layer.opacity < 1).sort((a, b) => depth(a) - depth(b))
    gl.enable(gl.POLYGON_OFFSET_FILL)
    for (const s of [...shown.filter(o => o.layer.opacity === 1), ...clear]) {
      // Several can be in the same place, and so can the cut, so have the smallest on top
      const i = this.solids.length + this.slices.indexOf(s)
      gl.polygonOffset(-i, -i * 2)
      paint(s.cap, {clip: false, tint: tint(s), alpha: s.layer.opacity, write: true})
    }
    gl.disable(gl.POLYGON_OFFSET_FILL)
    shown.forEach(s => paint(s.contour, {line: 1.5 * s.thick, clip: false, tint: ink}))
  }

  paint(target, {
    elements = null,
    mode = this.gl.TRIANGLES,
    alpha = 1,
    shade = 0,
    size = 0,
    line = 0,
    round = 0,
    tint = null,
    bold = 1,
    clip = true,
    write = alpha === 1,
    hidden = false
  } = {}) {
    // Draw one of the buffers

    if (!target.count) {
      return
    }
    const {gl, paper: {w, h, px, cut}} = this
    const {program, uniforms: u, instanced} = this.programs[target.kind]
    gl.useProgram(program)
    const matrix = [...this.view.matrix]
    for (let i = 0; i < 16; i += 4) {
      matrix[i] += this.shift[0] * 2 / w * matrix[i + 3]
      matrix[i + 1] += this.shift[1] * 2 / h * matrix[i + 3]
    }
    gl.uniformMatrix4fv(u.camera, false, matrix)
    gl.uniform3fv(u.eye || null, this.view.eye)
    gl.uniform2f(u.viewport || null, w, h)
    gl.uniform1f(u.px || null, px)
    gl.uniform1f(u.morph, this.morph)
    gl.uniform1f(u.alpha, alpha)
    if (u.table) {
      gl.uniform1i(u.table, 1)
      gl.uniform1f(u.steps, this.steps)
    }
    gl.uniform1f(u.shade || null, shade)
    gl.uniform1f(u.size || null, size * px)
    gl.uniform1f(u.width || null, line * px)
    gl.uniform1f(u.round || null, round)
    gl.uniform1f(u.bold || null, bold)
    gl.uniform4fv(u.tint || null, tint || [0, 0, 0, 0])
    gl.uniform4fv(u.cut || null, clip && cut ? cut : [0, 0, 0, 1])
    gl.depthMask(write && !hidden)
    gl.depthFunc(hidden ? gl.GREATER : gl.LEQUAL)
    gl.bindVertexArray(target.vao)
    if (elements) {
      gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, elements.elements)
      gl.drawElements(mode, elements.faces.length, gl.UNSIGNED_INT, 0)
    } else if (instanced) {
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 6, target.count)
    } else {
      gl.drawArrays(mode, 0, target.count)
    }
  }

  confirm(space = 'srgb') {
    // Browsers ignore color spaces that they don't support, and then every color would be wrong
    const {display} = this.scene
    if (space !== display) {
      throw new Error(`This browser cannot draw in ${display}, use a Chromium based one or set display to srgb`)
    }
  }

  backdrop() {
    return this.background ? css(this.background, this.scene.display) : gray(THEMES[this.scene.theme].back)
  }

  image() {
    // Draw the scene at the size it asks for, smoothing it by drawing it larger than needed

    const {size: [width, height], scale, display} = this.scene
    this.settle()
    const extra = Math.max(width, height) * scale * 2 <= this.gl.getParameter(this.gl.MAX_RENDERBUFFER_SIZE) ? 2 : 1
    this.draw(width, height, scale * extra)
    while (this.refine()) {
      // Keep going until it is as smooth as it gets
    }
    const target = document.createElement('canvas')
    target.width = Math.round(width * scale)
    target.height = Math.round(height * scale)
    const pen = target.getContext('2d', {colorSpace: display})
    this.confirm(pen.getContextAttributes?.().colorSpace)
    pen.imageSmoothingQuality = 'high'
    pen.fillStyle = this.backdrop()
    pen.fillRect(0, 0, target.width, target.height)
    for (const layer of [this.under, this.canvas, this.over]) {
      pen.drawImage(layer, 0, 0, target.width, target.height)
    }
    return new Promise((resolve, reject) => {
      target.toBlob(blob => blob ? resolve(blob) : reject(new Error('The image could not be created')), 'image/png')
    })
  }

  // ---- Picking ----

  pick(x, y) {
    // Find the closest visible color on an opaque solid

    if (this.moving) {
      return null
    }
    if (this.is2D) {
      return this.flat.pick(x, y)
    }
    const found = this.strike(...this.view.ray(x, y))
    if (!found) {
      return null
    }
    const {best: {at, corners, weights, stride}, from} = found
    const shift = stride === 6 ? 3 : 0
    const rgb = AXES.map(d => clamp(corners.reduce((sum, c, i) => sum + from[c + shift + d] * weights[i], 0), 0, 1))
    return {point: this.fromScene(at), color: css(rgb, this.scene.display)}
  }

  covered(spot) {
    // Check if something opaque is in front of a spot, other than what it is right on

    const {projection} = this.scene
    const {eye, back} = this.view
    const toward = projection === 'orthographic' ? back : AXES.map(d => eye[d] - spot[d])
    const far = Math.hypot(...toward)
    const unit = AXES.map(d => toward[d] / far)
    return Boolean(this.strike(
      AXES.map(d => spot[d] + unit[d] * 0.02), unit, projection === 'orthographic' ? Infinity : far
    ))
  }

  bundle(list, stride, faces) {
    // Sort triangles by where they are, and get spheres around every so many of them, and around batches of those

    if (!this.bundles.has(list)) {
      const total = (faces ? faces.length : list.length / stride) / 3
      const corner = (k, d) => list[(faces ? faces[k] : k) * stride + d]
      const low = [Infinity, Infinity, Infinity]
      const high = [-Infinity, -Infinity, -Infinity]
      for (let k = 0; k < total * 3; k++) {
        for (let d = 0; d < 3; d++) {
          const at = corner(k, d)
          low[d] = Math.min(low[d], at)
          high[d] = Math.max(high[d], at)
        }
      }
      // With the bits of all axes taking turns, those that are close to each other mostly end up close in order as well
      const fine = 1023 / Math.max(...AXES.map(d => high[d] - low[d]), 1e-9)
      const keys = new Float64Array(total)
      for (let i = 0; i < total; i++) {
        let key = 0
        for (let d = 0; d < 3; d++) {
          key |= spread((corner(i * 3, d) - low[d]) * fine) << d
        }
        keys[i] = key * total + i
      }
      const order = Uint32Array.from(keys.sort(), key => key % total)
      const small = this.spheres(
        total * 3, BUNDLE * 3, (k, d) => corner(order[Math.floor(k / 3)] * 3 + k % 3, d), () => 0
      )
      const large = this.spheres(small.length / 4, BATCH, (k, d) => small[k * 4 + d], k => Math.sqrt(small[k * 4 + 3]))
      this.bundles.set(list, {order, small, large})
    }
    return this.bundles.get(list)
  }

  spheres(total, size, place, reach) {
    // Get the center and the squared radius of a sphere around every so many things in a row

    const around = new Float64Array(Math.ceil(total / size) * 4)
    for (let i = 0, n = 0; i < total; i += size, n += 4) {
      const low = [Infinity, Infinity, Infinity]
      const high = [-Infinity, -Infinity, -Infinity]
      for (let k = i; k < Math.min(i + size, total); k++) {
        const room = reach(k)
        for (let d = 0; d < 3; d++) {
          const at = place(k, d)
          low[d] = Math.min(low[d], at - room)
          high[d] = Math.max(high[d], at + room)
        }
      }
      // A little more, so that rounding never leaves anything out
      const radius = Math.hypot(...AXES.map(d => high[d] - low[d])) / 2 + 1e-6
      around.set([...AXES.map(d => (low[d] + high[d]) / 2), radius * radius], n)
    }
    return around
  }

  strike(origin, direction, within = null) {
    // Find the closest place on something opaque that a ray gets to, or any that is within a distance

    const cut = this.plane()
    const [ox, oy, oz] = origin
    const [dx, dy, dz] = direction
    let best = null
    const test = (list, stride, a, b, c, clip) => {
      const [ax, ay, az] = [list[a], list[a + 1], list[a + 2]]
      const [ux, uy, uz] = [list[b] - ax, list[b + 1] - ay, list[b + 2] - az]
      const [vx, vy, vz] = [list[c] - ax, list[c + 1] - ay, list[c + 2] - az]
      const [px, py, pz] = [dy * vz - dz * vy, dz * vx - dx * vz, dx * vy - dy * vx]
      const det = ux * px + uy * py + uz * pz
      if (Math.abs(det) < 1e-12) {
        return
      }
      const [tx, ty, tz] = [ox - ax, oy - ay, oz - az]
      const v = (tx * px + ty * py + tz * pz) / det
      const [qx, qy, qz] = [ty * uz - tz * uy, tz * ux - tx * uz, tx * uy - ty * ux]
      const w = (dx * qx + dy * qy + dz * qz) / det
      const t = (vx * qx + vy * qy + vz * qz) / det
      if (v < 0 || w < 0 || v + w > 1 || t <= 0 || (best && t >= best.t) || (within !== null && t >= within)) {
        return
      }
      const at = [ox + dx * t, oy + dy * t, oz + dz * t]
      if (clip && cut && dot(cut, at) > cut[3]) {
        return
      }
      best = {t, at, corners: [a, b, c], weights: [1 - v - w, v, w], stride}
    }
    const length = dx * dx + dy * dy + dz * dz
    const near = (around, n) => {
      const [x, y, z] = [around[n] - ox, around[n + 1] - oy, around[n + 2] - oz]
      const along = x * dx + y * dy + z * dz
      return x * x + y * y + z * z - along * along / length <= around[n + 3]
    }
    const search = (list, stride, faces, clip) => {
      // Test all triangles, other than those that are in a sphere that the ray is nowhere near
      const last = best
      const {order, small, large} = this.bundle(list, stride, faces)
      const bundles = small.length / 4
      for (let i = 0; i < bundles; i++) {
        if (i % BATCH === 0 && !near(large, i / BATCH * 4)) {
          i += BATCH - 1
          continue
        }
        if (!near(small, i * 4)) {
          continue
        }
        const end = Math.min((i + 1) * BUNDLE, order.length)
        for (let n = i * BUNDLE; n < end; n++) {
          const k = order[n] * 3
          const [a, b, c] = faces ? [faces[k], faces[k + 1], faces[k + 2]] : [k, k + 1, k + 2]
          test(list, stride, a * stride, b * stride, c * stride, clip)
          if (best && within !== null) {
            return true
          }
        }
      }
      return best !== last
    }
    let from = null
    for (const s of this.solids) {
      if (best && within !== null) {
        break
      }
      if (!faced(s.layer) || s.layer.opacity < 1) {
        continue
      }
      // Only the cut of a wire can have a face
      if (s.layer.style === 'solid' && search(s.position, 3, s.topology.faces, true)) {
        from = s.color
      }
      if (cut && s.capData && search(s.capData, 6, null, false)) {
        from = s.capData
      }
    }
    for (const {layer, capData, waits} of this.slices) {
      if (!waits && layer.opacity === 1 && capData && search(capData, 6, null, false)) {
        from = capData
      }
    }
    return best && {best, from}
  }
}
