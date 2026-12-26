import * as T from 'three'
import { kit, bend, tau, type XYZ } from './parts'

export function reactor() {
  const { m, part, add, box, cyl, head, ring, pipe, flange, wheel, gauge, anchor, flow, finish } = kit()
  const { steel, bright, smoke, dark, black, iron, paint, brass } = m
  steel.side = smoke.side = bright.side = T.DoubleSide
  part('Support frame', [0, -1.35, 0])
  for (const x of [-1, 1])
    for (const z of [-1, 1]) {
      box(smoke, [x, -1.79, z], [0.18, 2.23, 0.18], 0.018)
      box(iron, [x, -2.92, z], [0.42, 0.095, 0.42], 0.02)
      box(dark, [x, -0.86, z], [0.25, 0.53, 0.25], 0.02)
      for (const dx of [-0.15, 0.15]) cyl(bright, [x + dx, -2.86, z + 0.12], 0.034, 0.09, 'y', 6)
      box(smoke, [x, -2.19, 0], [0.091, 0.1, 2])
    }
  box(iron, [0, -2.19, -1], [2, 0.1, 0.09])
  part('Inner reaction chamber', [0, -0.14, 0], [0, 0, 0], 0.11)
  add(new T.CylinderGeometry(1.26, 1.26, 2.8, 80, 1, true), steel, [0, -0.13, 0])
  head(steel, [0, -1.53, 0], 1.26, 0.56)
  ring(bright, [0, -1.52, 0], 1.25, 0.04)
  for (const side of [-1, 1]) {
    part('Outer vessel shell ' + side, [side * 2.12, 0, 0], [side * 1.77, 0, 0], 0.075)
    const shell = (r: number, h: number) =>
      new T.CylinderGeometry(r, r, h, 64, 1, true, side === 1 ? 0 : Math.PI, Math.PI)
    add(shell(1.42, 2.61), steel, [0, -0.135, 0])
    for (const y of [-1.43, -1.32, 0.93, 1.16]) {
      add(shell(1.434, 0.077), smoke, [0, y, 0])
      add(shell(1.446, 0.017), bright, [0, y + 0.038, 0])
    }
    for (const y of [-1.2, -0.5, 0.25, 0.78]) cyl(bright, [side * 0.056, y, 1.426], 0.032, 0.038, 'z', 6)
  }
  part('Thermal jacket', [-0.25, -0.8, -1.13], [0, 0, 0], 0.22)
  const helix: XYZ[] = []
  for (let i = 0; i <= 360; i++) {
    const a = (tau * i) / 30
    helix.push([1.335 * Math.sin(a), -1.36 + i * 0.0065, 1.335 * Math.cos(a)])
  }
  const coil = new T.CatmullRomCurve3(helix.map((p) => new T.Vector3(...p)))
  add(new T.TubeGeometry(coil, 540, 0.074, 10), smoke, [0, 0, 0])
  flow(coil, 0x60d9ff, 3.8)
  for (const y of [-1.24, 0.77]) {
    pipe(steel, 0.107, [
      [-1.16, y, 0],
      [-1.94, y, 0],
      [-1.94, y, 0.77],
    ])
    flange([-1.64, y, 0], 0.176, 'x')
    wheel(-1.94, y + 0.28, 0.39, 0.146)
    flange([-1.94, y, 0.73], 0.15, 'z')
  }
  anchor(5, [-1.94, 0.77, 0.76])
  part('Upper vessel head', [0, 1.04, 0], [0, 0.58, 0], 0.24)
  head(steel, [0, 1.26, 0], 1.375, 0.577)
  for (const y of [1.162, 1.26]) cyl(smoke, [0, y, 0], 1.51, 0.083, 'y', 80)
  cyl(black, [0, 1.21, 0], 1.49, 0.024, 'y', 80)
  for (let i = 0; i < 42; i++) {
    const a = (tau * i) / 42
    cyl(bright, [1.437 * Math.cos(a), 1.21, 1.437 * Math.sin(a)], 0.044, 0.273, 'y', 6)
  }
  cyl(iron, [0, 1.77, 0], 0.51, 0.194)
  flange([0, 1.87, 0], 0.539, 'y', 16)
  part('Gearbox', [0, 1.87, 0], [0, 0.76, 0])
  box(dark, [0, 2.13, 0], [0.7, 0.39, 0.69], 0.07)
  for (const y of [1.96, 2.31]) box(smoke, [0, y, 0], [0.8, 0.07, 0.79], 0.02)
  cyl(brass, [0, 2.13, 0.352], 0.082, 0.046, 'z', 6)
  part('Agitator motor', [0, 2.74, 0], [0, 0.83, 0], 1, true)
  cyl(dark, [0, 2.83, 0], 0.342, 0.94, 'y', 48)
  cyl(iron, [0, 3.257, 0], 0.365, 0.194, 'y', 48)
  for (let i = 0; i < 28; i++) {
    const a = (tau * i) / 28
    cyl(smoke, [0.345 * Math.cos(a), 2.807, 0.345 * Math.sin(a)], 0.021, 0.687, 'y', 8)
  }
  for (const y of [2.404, 3.15]) ring(bright, [0, y, 0], 0.356, 0.024)
  box(paint, [0.37, 2.77, 0], [0.21, 0.352, 0.386], 0.034)
  anchor(4, [0.47, 2.77, 0.08])
  anchor(6, [0.36, 2.52, 0.08])
  part('Rotating shaft', [0, 0.98, 0], [0, 0.53, 0])
  cyl(bright, [0, 0.34, 0], 0.07, 3.55)
  anchor(3, [0, 2, 0.36])
  for (const y of [-1.01, -0.06]) {
    part('Impeller ' + y, [0, y + 0.13, 0])
    cyl(iron, [0, y, 0], 0.157, 0.25)
    for (let i = 0; i < 4; i++) {
      add(
        new T.BoxGeometry(0.79, 0.22, 0.06)
          .rotateX(0.73)
          .translate(0.48, y, 0)
          .rotateY((i * tau) / 4),
        bright,
        [0, 0, 0],
      )
    }
  }
  part('Internal baffles', [0, -0.46, 0.92])
  for (let i = 0; i < 4; i++)
    add(
      new T.BoxGeometry(0.223, 2.16, 0.053).translate(1.118, -0.21, 0).rotateY((i * tau) / 4),
      smoke,
      [0, 0, 0],
    )
  part('Liquid volume', [0, -0.14, 0])
  cyl(m.liquid, [0, -0.59, 0], 1.24, 1.91, 'y', 64)
  for (let i = 0; i < 8; i++) {
    const loop = []
    for (let j = 0; j < 80; j++) {
      const a = (tau * j) / 80
      const r = 0.78 + 0.27 * Math.cos(a * 2 + i)
      loop.push(new T.Vector3(r * Math.sin(a), -0.61 + 0.7 * Math.sin(a * 2 + i), r * Math.cos(a)))
    }
    flow(new T.CatmullRomCurve3(loop, true), i % 2 ? 0xff9831 : 0x9ddfee, 1.4)
  }
  part('Reactant inlets', [-1.16, 1.12, 0], [0, 0.58, 0])
  for (const z of [-0.46, 0.33]) {
    const points: XYZ[] = [
      [-2.36, 2.23, z],
      [-0.85, 2.23, z],
      [-0.85, 1.49, z],
    ]
    pipe(bright, 0.094, points)
    flange([-2.24, 2.23, z], 0.158, 'x')
    flange([-0.85, 1.91, z], 0.156)
    wheel(-1.55, 2.54, z, 0.176)
    flow(
      bend([
        [-2.36, 2.23, z + 0.11],
        [-0.85, 2.23, z + 0.11],
        [-0.85, -0.27, z + 0.11],
      ]),
      0x56cfff,
    )
  }
  part('Product outlet valve', [0, -1.97, 0])
  const outlet: XYZ[] = [
    [0, -1.989, 0],
    [0, -2.57, 0],
    [1.91, -2.57, 0],
  ]
  pipe(bright, 0.113, outlet)
  flange([0, -2.26, 0], 0.21)
  flange([1.84, -2.57, 0], 0.192, 'x')
  cyl(brass, [0.76, -2.57, 0], 0.17, 0.29, 'x')
  wheel(0.76, -2.23, 0, 0.18)
  flow(
    bend([
      [0, -1.97, 0.123],
      [0, -2.57, 0.123],
      [1.91, -2.57, 0.123],
    ]),
    0x88ddd2,
  )
  part('Temperature probe', [0.83, 0, 0.92])
  flange([0, 0.12, 1.53], 0.287, 'z', 12)
  cyl(smoke, [0, 0.12, 1.42], 0.218, 0.226, 'z')
  cyl(black, [0, 0.12, 1.601], 0.18, 0.05, 'z')
  ring(brass, [0, 0.12, 1.63], 0.14, 0.019, 'z')
  anchor(0, [0, 0.12, 1.657])
  add(new T.PlaneGeometry(0.77, 0.29), m.label, [0, -0.588, 1.452])
  part('Level sensor', [1.39, 0, 0.51])
  for (const y of [-1, 0.79])
    pipe(smoke, 0.062, [
      [1.18, y, 0.413],
      [1.7, y, 0.413],
    ])
  cyl(bright, [1.7, -0.103, 0.413], 0.083, 1.84)
  for (let i = 0; i < 14; i++) cyl(i < 9 ? paint : black, [1.7, i * 0.12 - 0.91, 0.413], 0.087, 0.032)
  anchor(2, [1.7, 0.11, 0.491])
  part('Pressure transmitter', [0.66, 1.37, 0.46], [0, 0.58, 0])
  gauge(0.58, 1.987, 0.75, 0.217)
  anchor(1, [0.58, 1.987, 0.811])
  part('Relief valve', [1.06, 1.3, -0.23], [0, 0.58, 0])
  cyl(brass, [0.96, 1.92, -0.42], 0.12, 0.82)
  flange([0.96, 1.81, -0.42], 0.177)
  pipe(steel, 0.084, [
    [0.96, 2.08, -0.42],
    [1.66, 2.08, -0.42],
    [1.66, 1.68, -0.42],
  ])
  wheel(0.96, 2.42, -0.42)
  return finish()
}
