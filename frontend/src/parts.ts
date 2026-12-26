import * as T from 'three'
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js'
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js'

export type XYZ = [number, number, number]
export const v = (a: XYZ) => new T.Vector3(...a)
const directions = { x: [1, 0, 0], y: [0, 1, 0], z: [0, 0, 1] } as const
type Axis = keyof typeof directions
const up = new T.Vector3(0, 1, 0)
export const tau = Math.PI * 2

export function texture(w: number, h: number, draw: (ctx: CanvasRenderingContext2D) => void) {
  const c = document.createElement('canvas')
  c.width = w
  c.height = h
  draw(c.getContext('2d')!)
  const map = new T.CanvasTexture(c)
  map.colorSpace = T.SRGBColorSpace
  map.anisotropy = 4
  return map
}

function brushed() {
  const map = texture(512, 512, (ctx) => {
    ctx.fillStyle = '#e7e7e7'
    ctx.fillRect(0, 0, 512, 512)
    let seed = 173
    const rand = () => (seed = (seed * 16807) % 2147483647) / 2147483647
    for (let i = 0; i < 32000; i++) {
      ctx.fillStyle = rand() > 0.5 ? '#1111' : '#fff4'
      ctx.fillRect(rand() * 600 - 88, rand() * 512, rand() * 90, 0.65)
    }
  })
  map.wrapS = map.wrapT = T.RepeatWrapping
  map.repeat.set(4, 3)
  return map
}

export function materials() {
  const grain = brushed()
  const metal = (color: number, roughness = 0.36, metalness = 0.8) =>
    new T.MeshStandardMaterial({ color, roughness, metalness, map: grain })
  const dial = texture(256, 256, (c) => {
    c.translate(128, 128)
    c.fillStyle = '#fffde5'
    c.fillRect(-128, -128, 256, 256)
    c.fillStyle = '#141718'
    for (let i = -20; i <= 20; i++) {
      c.save()
      c.rotate(i * 0.12)
      c.fillRect(-2, -110, 4, i % 5 ? 12 : 28)
      c.restore()
    }
    c.rotate(0.8)
    c.fillStyle = '#c42d09'
    c.fillRect(-5, -92, 10, 110)
  })
  const label = texture(512, 192, (c) => {
    c.fillStyle = '#151a20'
    c.fillRect(0, 0, 512, 192)
    c.fillStyle = '#f4f5f5'
    c.font = 'bold 74px Arial'
    c.fillText('LINEGUARD', 35, 92)
    c.fillStyle = '#ff972d'
    c.fillRect(36, 124, 80, 26)
    c.fillStyle = '#bbb'
    for (let i = 0; i < 3; i++) c.fillRect(135, 124 + 10 * i, 320 - i * 36, 5)
  })
  return {
    steel: metal(0xa5b0b6, 0.26, 0.87),
    bright: metal(0xf0f1ee, 0.23, 0.86),
    smoke: metal(0x73797e, 0.31),
    dark: metal(0x30363c, 0.42, 0.58),
    black: metal(0x111418, 0.52, 0.4),
    iron: metal(0x575d61, 0.48, 0.61),
    brass: metal(0xe39a4a, 0.29),
    paint: metal(0xff8616, 0.35, 0.34),
    red: metal(0xbc321a, 0.34, 0.38),
    dial: new T.MeshBasicMaterial({ map: dial }),
    label: new T.MeshBasicMaterial({ map: label }),
    fire: new T.MeshBasicMaterial({ color: 0xff8e25 }),
    liquid: new T.MeshPhysicalMaterial({
      color: 0x58b5c5,
      transparent: true,
      opacity: 0.4,
      roughness: 0.17,
      depthWrite: false,
    }),
  }
}
type Surface = T.Material
export type Part = {
  group: T.Group
  spread: T.Vector3
  open: T.Vector3
  fade: number
  alarm: boolean
  solids: T.Mesh<T.BufferGeometry, T.Material>[]
  lines: T.LineSegments[]
}
export type Anchor = { group: T.Group; point: T.Vector3 }
export type Path = { curve: T.Curve<T.Vector3>; color: number; group: T.Group; speed: number }

export function bend(points: XYZ[], r = 0.18) {
  const path = new T.CurvePath<T.Vector3>()
  const p = points.map(v)
  let start = p[0]
  for (let i = 1; i < p.length - 1; i++) {
    const mid = p[i],
      prev = p[i - 1],
      next = p[i + 1]
    const cut = Math.min(r, mid.distanceTo(prev) * 0.48, mid.distanceTo(next) * 0.48)
    const a = mid.clone().lerp(prev, cut / mid.distanceTo(prev))
    const b = mid.clone().lerp(next, cut / mid.distanceTo(next))
    path.add(new T.LineCurve3(start, a))
    path.add(new T.QuadraticBezierCurve3(a, mid, b))
    start = b
  }
  path.add(new T.LineCurve3(start, p[p.length - 1]))
  return path
}

export function kit() {
  const m = materials(),
    root = new T.Group()
  const parts: Part[] = [],
    anchors: Anchor[] = [],
    paths: Path[] = []
  const batches = new Map<Part, Map<Surface, T.BufferGeometry[]>>()
  let current: Part
  function part(name: string, spread: XYZ, open: XYZ = [0, 0, 0], fade = 1, alarm = false) {
    current = {
      group: new T.Group(),
      spread: v(spread),
      open: v(open),
      fade,
      alarm,
      solids: [],
      lines: [],
    }
    current.group.name = name
    root.add(current.group)
    parts.push(current)
    batches.set(current, new Map())
    return current.group
  }
  function add(g: T.BufferGeometry, s: Surface, at: XYZ, axis: Axis = 'y') {
    if (axis !== 'y')
      g.applyQuaternion(new T.Quaternion().setFromUnitVectors(up, new T.Vector3(...directions[axis])))
    g.translate(...at)
    const batch = batches.get(current)!
    if (!batch.has(s)) batch.set(s, [])
    batch.get(s)!.push(g.index ? g.toNonIndexed() : g)
  }
  function box(s: Surface, at: XYZ, size: XYZ, r = 0) {
    add(r ? new RoundedBoxGeometry(...size, 1, r) : new T.BoxGeometry(...size), s, at)
  }
  function cyl(s: Surface, at: XYZ, r: number, len: number, axis: Axis = 'y', n = 24, r2 = r) {
    add(new T.CylinderGeometry(r, r2, len, n), s, at, axis)
  }
  function head(s: Surface, at: XYZ, r: number, depth: number, axis: Axis = 'y') {
    add(new T.SphereGeometry(r, 48, 20).scale(1, depth / r, 1), s, at, axis)
  }
  function ring(s: Surface, at: XYZ, r: number, d: number, axis: Axis = 'y') {
    add(new T.TorusGeometry(r, d, 8, 40).rotateX(Math.PI / 2), s, at, axis)
  }
  function pipe(s: Surface, r: number, points: XYZ[], radius = 0.18) {
    const curve = bend(points, radius)
    add(new T.TubeGeometry(curve, (points.length - 1) * 10, r, r > 0.1 ? 20 : 12, false), s, [0, 0, 0])
    return curve
  }
  function flange(at: XYZ, r: number, axis: Axis = 'y', n = 10, s: Surface = m.smoke) {
    const offset = (a: number, b = 0, c = 0): XYZ => {
      const [x, y, z] = at
      if (axis === 'x') return [x + a, y + b, z + c]
      if (axis === 'z') return [x + b, y + c, z + a]
      return [x + b, y + a, z + c]
    }
    cyl(m.black, at, r * 0.97, r * 0.36, axis, 40)
    for (const side of [-1, 1]) cyl(s, offset(side * r * 0.105), r, r * 0.16, axis, 40)
    for (let i = 0; i < n; i++) {
      const angle = (tau * i) / n
      cyl(
        m.bright,
        offset(0, 0.81 * r * Math.cos(angle), 0.81 * r * Math.sin(angle)),
        Math.min(0.045, r * 0.087),
        r * 0.52,
        axis,
        6,
      )
    }
  }
  function wheel(x: number, y: number, z: number, r = 0.19, s: Surface = m.red) {
    cyl(m.brass, [x, y - 0.12, z], 0.038, 0.26)
    cyl(m.smoke, [x, y, z], 0.055, 0.065)
    ring(s, [x, y, z], r, 0.023)
    box(s, [x, y, z], [r * 2, 0.032, 0.032])
    box(s, [x, y, z], [0.032, 0.032, r * 2])
  }
  function gauge(x: number, y: number, z: number, r = 0.145) {
    cyl(m.brass, [x, y - r, z], 0.033, r * 1.7)
    cyl(m.black, [x, y, z], r, 0.105, 'z', 32)
    ring(m.bright, [x, y, z + 0.055], r * 0.91, r * 0.1, 'z')
    add(new T.CircleGeometry(r * 0.85, 32), m.dial, [x, y, z + 0.057])
  }
  function anchor(i: number, point: XYZ) {
    anchors[i] = { group: current.group, point: v(point) }
  }
  function flow(curve: Path['curve'], color: number, speed = 1) {
    paths.push({ curve, group: current.group, color, speed })
  }
  // Batch fasteners, pipes and fittings by moving assembly, keeping animation pivots independent.
  function finish() {
    for (const [item, batch] of batches) {
      for (const [surface, geo] of batch) {
        const merged = mergeGeometries(geo)
        const material = surface.clone()
        const mesh = new T.Mesh(merged, material)
        mesh.castShadow = mesh.receiveShadow = !surface.transparent
        item.solids.push(mesh)
        item.group.add(mesh)
        if (surface instanceof T.MeshStandardMaterial) {
          const line = new T.LineSegments(
            new T.EdgesGeometry(merged, 25),
            new T.LineBasicMaterial({
              color: 0xa5d5e1,
              transparent: true,
              opacity: 0,
              depthWrite: false,
            }),
          )
          line.visible = false
          item.group.add(line)
          item.lines.push(line)
        }
      }
    }
    return { root, parts, anchors, paths }
  }
  return { m, part, add, box, cyl, head, ring, pipe, flange, wheel, gauge, anchor, flow, finish }
}
export type Machine = ReturnType<ReturnType<typeof kit>['finish']>
