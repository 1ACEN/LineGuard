import { PlaneGeometry } from 'three'
import { kit, bend, type XYZ } from './parts'

export function boiler() {
  const { m, part, add, box, cyl, head, ring, pipe, flange, wheel, gauge, anchor, flow, finish } = kit()
  const { steel, bright, smoke, dark, black, iron, paint, brass } = m
  const cold = 0x4acbff,
    hot = 0xff8025,
    steam = 0xd6f5ff
  part('Skid and columns', [0, -1.12, 0])
  for (const z of [-1.31, 1.34]) {
    for (const y of [-2.02, -1.82]) box(iron, [0, y, z], [4.85, 0.047, 0.24])
    box(dark, [0, -1.92, z], [4.76, 0.19, 0.09])
    for (const x of [-2.19, 2.19]) {
      box(iron, [x, -2.09, z], [0.44, 0.12, 0.39], 0.018)
      box(dark, [x, -0.21, z], [0.16, 3.2, 0.16], 0.02)
      box(smoke, [x, -1.73, z], [0.29, 0.14, 0.28], 0.013)
      for (const dx of [-0.15, 0.15]) cyl(bright, [x + dx, -1.99, z + 0.12], 0.037, 0.082, 'y', 6)
    }
  }
  for (let i = -2; i <= 2; i++) box(dark, [i, -1.92, 0], [0.14, 0.2, 2.7])
  part('Combustion chamber', [0, -0.62, -0.36], [0, 0, 0], 0.34)
  anchor(7,[.82,.72,1.53])
  box(black, [0, -0.27, -0.22], [3.82, 2.41, 1.75], 0.1)
  box(m.fire, [0, -0.61, 0.673], [3.4, 1.04, 0.03])
  for (let i = 0; i < 14; i++) box(dark, [-1.65 + i * 0.25, -0.61, 0.704], [0.178, 1.2, 0.05])
  flow(
    bend(
      [
        [0, -1, 0.79],
        [0, 0.76, 0.79],
        [0, 0.76, -1.56],
        [0, -0.52, -1.56],
      ],
      0.39,
    ),
    hot,
  )
  // Segmented insulated panels leave a service opening over the front tube bank.
  for (const side of [-1, 1]) {
    part(side === 1 ? 'Right casing' : 'Left casing', [1.65 * side, 0, 0], [1.42 * side, 0, 0], 0.08)
    for (let j = 0; j < 3; j++) {
      const z = (j - 1) * 0.85
      box(dark, [side * 2.06, -0.17, z], [0.21, 2.93, 0.833], 0.035)
      for (const y of [-1.48, 1.12])
        for (const dz of [-0.31, 0.31]) cyl(steel, [side * 2.18, y, z + dz], 0.031, 0.05, 'x', 6)
    }
    for (const y of [-1.61, 1.24, 0.17]) {
      box(iron, [side * 2.16, y, 0], [0.11, 0.105, 2.76], 0.013)
    }
    box(dark, [side * 1.78, -0.25, 1.29], [0.7, 2.83, 0.25], 0.038)
    for (let i = 0; i < 7; i++)
      box(black, [side * 1.78, 0.98 - i * 0.083, 1.42], [0.48, 0.042, 0.075], 0.012)
    for (const x of [1.53, 2.03])
      for (const y of [-1.49, -0.07, 1.04]) cyl(steel, [side * x, y, 1.42], 0.029, 0.04, 'z', 6)
  }
  part('Rear casing', [0, 0, -1.8], [0, 0, -1.35], 0.08)
  box(dark, [0, -0.13, -1.26], [4.28, 2.92, 0.16], 0.04)
  for (const x of [-1.95, -0.98, 0, 0.98, 1.95]) box(iron, [x, -0.13, -1.36], [0.11, 2.85, 0.14])
  part('Steam drum', [0, 1.32, 0])
  const dy = 1.51,
    dz = 0.68
  cyl(steel, [0, dy, dz], 0.676, 3.88, 'x', 64)
  for (const side of [-1, 1]) {
    head(steel, [side * 1.94, dy, dz], 0.676, 0.36, 'x')
    for (const x of [0.87, 1.84]) {
      cyl(smoke, [side * x, dy, dz], 0.694, 0.117, 'x', 64)
      for (const dx of [-0.057, 0.057]) ring(bright, [side * x + dx, dy, dz], 0.694, 0.013, 'x')
    }
    cyl(iron, [side * 2.28, dy, dz], 0.39, 0.13, 'x', 48)
    flange([side * 2.37, dy, dz], 0.438, 'x', 16)
    cyl(dark, [side * 2.46, dy, dz], 0.283, 0.056, 'x', 40)
    ring(bright, [side * 2.495, dy, dz], 0.23, 0.016, 'x')
    box(black, [side * 2.51, dy, dz], [0.09, 0.082, 0.52], 0.018)
    cyl(brass, [side * 2.57, dy, dz], 0.064, 0.12, 'x', 6)
  }
  add(new PlaneGeometry(0.9, 0.337), m.label, [0, dy, 1.368])
  for (const x of [-0.46, 0.46]) box(smoke, [x, dy, 1.356], [0.025, 0.36, 0.026])
  gauge(1.37, 2.31, 0.92, 0.19)
  gauge(-1.34, 2.27, 0.82)
  anchor(0, [1.37, 2.31, 1.01])
  anchor(3, [-1.8, 1.54, 1.32])
  part('Blowdown and water drum', [0, -0.83, 0.33])
  cyl(smoke, [0, -1.33, 0.97], 0.383, 3.93, 'x', 48)
  for (const x of [-1.87, -1.26, 1.26, 1.87]) {
    ring(bright, [x, -1.33, 0.97], 0.384, 0.023, 'x')
  }
  for (const side of [-1, 1]) head(steel, [side * 1.94, -1.33, 0.97], 0.385, 0.16, 'x')
  part('Water-wall risers', [0, 0, 1.38], [-0.54, 0, 0.74])
  for (let i = 0; i < 22; i++) {
    const x = -1.36 + i * 0.129
    const pts: XYZ[] = [
      [x, -1.3, 1.09],
      [x, -1.04, 1.33],
      [x, -0.79, 1.52],
      [x, 0.62, 1.52],
      [x, 1.24, 0.98],
    ]
    pipe(i % 4 === 0 ? bright : steel, 0.054, pts, 0.25)
    for (const y of [-0.79, 0.56]) cyl(smoke, [x, y, 1.52], 0.06, 0.058)
    if (i % 4 === 1) flow(bend(pts, 0.25), i < 11 ? cold : steam, 1.2)
  }
  for (const y of [-0.72, 0.44]) {
    box(iron, [0, y, 1.58], [2.98, 0.062, 0.047])
    for (const x of [-1.39, -0.7, 0, 0.7, 1.39]) cyl(bright, [x, y, 1.61], 0.026, 0.04, 'z', 6)
  }
  part('Burner assembly', [1.42, -0.3, 1], [0.65, 0, 0.1])
  cyl(iron, [2.35, -0.61, 0.13], 0.48, 0.57, 'x', 48)
  flange([2.64, -0.61, 0.13], 0.525, 'x', 16)
  cyl(black, [2.765, -0.61, 0.13], 0.343, 0.125, 'x', 40)
  ring(paint, [2.83, -0.61, 0.13], 0.311, 0.028, 'x')
  cyl(m.fire, [2.835, -0.61, 0.13], 0.235, 0.021, 'x', 40)
  for (let j = -2; j <= 2; j++) box(black, [2.853, -0.61 + j * 0.078, 0.13], [0.023, 0.024, 0.44])
  pipe(brass, 0.055, [
    [2.46, -0.87, 0.15],
    [2.46, -1.51, 0.15],
    [2.46, -1.51, -1.5],
  ])
  anchor(4, [2.86, -0.61, 0.13])
  for (const [i, name] of ['Superheater', 'Economizer', 'Air preheater'].entries()) {
    const y = 1.14 - i * 0.95
    part(name, [-0.45 * i, 0.7 - i * 0.43, -0.85 - i * 0.38])
    if(i===1) anchor(9,[2.15,.57,-.69])
    if(i===2) anchor(8,[2.14,-.97,.36])
    for (let j = 0; j < 6; j++) {
      const z = -0.25 - j * 0.143
      const pts: XYZ[] = [
        [-1.83, y + 0.33, z],
        [1.83, y + 0.33, z],
        [1.83, y + 0.115, z],
        [-1.83, y + 0.115, z],
        [-1.83, y - 0.1, z],
        [1.83, y - 0.1, z],
        [1.83, y - 0.32, z],
        [-1.83, y - 0.32, z],
      ]
      pipe(i === 0 ? steel : i === 1 ? smoke : iron, 0.06, pts, 0.1)
      if (j === 0) flow(bend(pts, 0.1), i === 1 ? cold : hot, 2)
    }
  }
  part('Exhaust duct', [0, 0.85, -1.7])
  box(iron, [0.26, 1.38, -0.85], [3.3, 0.54, 0.93], 0.045)
  pipe(
    smoke,
    0.305,
    [
      [1.46, 1.41, -0.85],
      [1.46, 2.26, -0.85],
      [2.39, 2.26, -0.85],
    ],
    0.43,
  )
  flange([2.31, 2.26, -0.85], 0.389, 'x', 12)
  cyl(black, [2.391, 2.26, -0.85], 0.293, 0.02, 'x', 40)
  anchor(5, [2.39, 2.26, -0.85])
  anchor(12,[2.41,1.91,-.67])
  part('Feedwater inlet', [-1.15, 0, 0.38])
  pipe(
    steel,
    0.119,
    [
      [-2.76, -1.37, -1.22],
      [-2.76, -1.37, 1.73],
      [-1.76, -1.37, 1.73],
      [-1.76, 1.1, 1.73],
      [-1.76, 1.33, 0.8],
    ],
    0.26,
  )
  for (const y of [-0.87, 0.3, 0.78]) flange([-1.76, y, 1.73], 0.196)
  cyl(brass, [-1.76, -0.31, 1.73], 0.16, 0.32)
  gauge(-1.76, 0.04, 1.88, 0.154)
  flange([-2.76, -1.37, 0.65], 0.2, 'z')
  wheel(-2.76, -1.04, 0.24)
  anchor(1, [-1.76, 0.04, 1.97])
  flow(
    bend(
      [
        [-2.76, -1.37, -1.22],
        [-2.76, -1.37, 1.86],
        [-1.76, -1.37, 1.86],
        [-1.76, 1.12, 1.86],
        [-1.76, 1.36, 0.88],
      ],
      0.26,
    ),
    cold,
  )
  part('Steam outlet', [0.62, 1.32, 0.25], [0, 0, 0], 1, true)
  const outlet: XYZ[] = [
    [0.53, 2.03, 0.68],
    [0.53, 2.86, 0.68],
    [-1.02, 2.86, 0.68],
    [-1.02, 2.86, -1.28],
  ]
  pipe(bright, 0.149, outlet, 0.327)
  flange([0.53, 2.31, 0.68], 0.226)
  flange([-0.18, 2.86, 0.68], 0.224, 'x')
  flange([-1.02, 2.86, -1.19], 0.226, 'z')
  flow(bend(outlet, 0.327), steam)
  part('Pressure safety valves', [-0.92, 1.4, 0])
  for (const x of [-0.6, -0.17]) {
    cyl(brass, [x, 2.36, 0.68], 0.09, 0.42)
    flange([x, 2.24, 0.68], 0.145)
    wheel(x, 2.64, 0.68, 0.175)
  }
  part('Outlet instrumentation', [0.92, 1.85, 0.6], [0, 0, 0], 1, true)
  cyl(brass, [0.53, 2.55, 0.91], 0.055, 0.35, 'z')
  cyl(paint, [0.53, 2.55, 1.087], 0.12, 0.14, 'z')
  cyl(black, [0.53, 2.55, 1.16], 0.087, 0.016, 'z')
  anchor(2, [0.53, 2.55, 1.17])
  anchor(6, [0.53, 2.84, 0.86])
  anchor(10,[.53,2.63,1.17])
  anchor(11,[-1.11,2.83,.32])
  part('Downcomers', [0.54, 0, 1.35])
  for (let j = 0; j < 2; j++) {
    const x = 1.62 + j * 0.32
    pipe(
      j === 0 ? steel : smoke,
      0.11,
      [
        [x, 1.37, 0.87],
        [x, 1.37, 1.72],
        [x, -1.34, 1.72],
        [x, -1.34, 0.95],
      ],
      0.29,
    )
    for (const y of [-0.88, 0.8]) flange([x, y, 1.72], 0.151, 'y', 8)
  }
  for (const side of [-1, 1]) {
    part('Service manifold ' + side, [side * 1.27, 0, -0.43])
    for (let i = 0; i < 3; i++) {
      const x = side * (2.31 + 0.16 * i),
        z = -1.17 + i * 0.235
      pipe(i === 1 ? brass : steel, 0.064, [
        [x, -1.69, z + 0.45],
        [x, -1.69, z],
        [x, 1.9, z],
        [side * 1.64, 1.9, z],
        [side * 1.64, 1.9, 0.51],
      ])
      for (const y of [-1.17, 0.57, 1.41]) cyl(smoke, [x, y, z], 0.088, 0.071)
    }
  }
  part('Inspection platform', [0, -0.46, 1.74], [0, -0.12, 0.42], 0.15)
  for (const z of [1.37, 2.02]) box(iron, [0, -1.71, z], [4.41, 0.13, 0.09])
  for (let i = 0; i < 49; i++) box(smoke, [-2.16 + i * 0.09, -1.66, 1.68], [0.043, 0.044, 0.67])
  for (const x of [-2.18, -1.17, 0, 1.17, 2.18]) {
    cyl(paint, [x, -1.28, 2.03], 0.026, 0.81)
    box(black, [x, -1.67, 2.04], [0.1, 0.19, 0.083])
  }
  for (const y of [-1.28, -0.875])
    pipe(
      paint,
      0.026,
      [
        [-2.18, y, 1.34],
        [-2.18, y, 2.03],
        [2.18, y, 2.03],
        [2.18, y, 1.34],
      ],
      0.09,
    )
  return finish()
}
