import * as T from 'three'
import { texture } from './parts'

export function boilerHall(scene: T.Scene) {
  const hall = new T.Group()
  const materials: T.MeshStandardMaterial[] = []
  function surface(color: number, roughness: number, metalness = 0) {
    const mat = new T.MeshStandardMaterial({ color, roughness, metalness })
    materials.push(mat)
    return mat
  }
  const floor = surface(0x474b51, 0.86)
  const wall = surface(0x353c43, 0.83)
  const steel = surface(0x687381, 0.37, 0.64)
  const pipe = surface(0x363b40, 0.4, 0.53)
  const trim = surface(0x986b3a, 0.6, 0.36)
  const black = surface(0x131b22, 0.71)
  const window = surface(0x788c9d, 0.47)
  window.emissive.set(0x303e4c)
  const lamp = surface(0xffd3a1, 0.7)
  lamp.emissive.set(0xff913d)
  lamp.emissiveIntensity = 3.5
  const warm = new T.Color(0xff9f62)
  function mesh(
    geometry: T.BufferGeometry,
    material: T.MeshStandardMaterial,
    x: number,
    y: number,
    z: number,
    pitch = 0,
  ) {
    const obj = new T.Mesh(geometry, material)
    obj.rotation.x = pitch
    obj.position.set(x, y, z)
    obj.receiveShadow = true
    hall.add(obj)
  }
  function box(
    mat: T.MeshStandardMaterial,
    x: number,
    y: number,
    z: number,
    w: number,
    h: number,
    d: number,
  ) {
    mesh(new T.BoxGeometry(w, h, d), mat, x, y, z)
  }
  box(floor, 0, -2.26, 11, 50, 0.25, 85)
  box(wall, 0, 9.4, 4.5, 28, 0.3, 42)
  box(wall, 0, 3.4, -15.5, 28, 12, 0.48)
  for (const side of [-1, 1]) {
    box(wall, side * 14, 3.28, 4.5, 0.22, 11.5, 42)
    box(wall, side * 9.4, 3.28, 25.45, 9.2, 11.5, 0.45)
    box(steel, side * 4.78, 1.6, 25.4, 0.31, 7.5, 0.72)
    for (let i = 0; i < 10; i++) {
      const z = i * 4.16 - 15
      const x = side * 12.6
      box(steel, x, 3.62, z, 0.34, 11.55, 0.45)
      box(black, x, 1.85, z, 0.46, 0.16, 0.56)
      box(wall, x, -1.91, z, 1, 0.5, 1)
      box(black, side * 13.88, 5.2, z + 1.9, 0.05, 2.05, 3.65)
      for (const off of [-1.22, -0.41, 0.41, 1.22])
        box(window, side * 13.84, 5.2, z + 1.9 + off, 0.06, 1.64, 0.6)
      box(steel, side * 7.9, 7.31, z, 0.18, 0.23, 2.0)
      box(lamp, side * 7.9, 7.15, z, 0.125, 0.06, 1.65)
      box(trim, side * 2.6, -2.126, z, 0.1, 0.011, 3.52)
    }
    for (const y of [1.4, 2.25, 3.02]) {
      mesh(new T.CylinderGeometry(0.26, 0.26, 54, 16), pipe, side * 10.65, y, 9.2, Math.PI / 2)
      for (let i = 0; i < 12; i++) {
        mesh(
          new T.CylinderGeometry(0.319, 0.319, 0.13, 16),
          steel,
          side * 10.65,
          y,
          i * 4.16 - 14.2,
          Math.PI / 2,
        )
      }
    }
    for (let j = 0; j < 8; j++) {
      const z = -11 + j * 3.67
      box(black, side * 5.65, -1.9, z, 0.29, 0.36, 0.27)
      box(trim, side * 5.65, -1.55, z, 0.058, 1.12, 0.062)
    }
    for (const y of [-1.07, -1.55]) box(trim, side * 5.65, y, 2, 0.05, 0.05, 26)
  }
  for (const z of [-14, -9.8, -5.6, -1.4, 2.8, 7, 11.2, 15.4, 19.6, 23.8]) {
    box(steel, 0, 8.65, z, 25.5, 0.36, 0.35)
    box(black, 0, 8.28, z, 25.5, 0.11, 0.52)
  }
  for (const x of [-10, -5, 0, 5, 10]) box(steel, x, 8.94, 4.4, 0.18, 0.34, 41)
  box(wall, 0, 8, 25.52, 28, 3.75, 0.43)
  box(steel, 0, 6.1, 25.54, 9.85, 0.24, 0.73)
  box(black, 0, 9.35, 25.85, 28.5, 0.28, 0.32)
  const sign = texture(512, 96, (c) => {
    c.fillStyle = '#17222b'
    c.fillRect(0, 0, 512, 96)
    c.fillStyle = '#c6c7bf'
    c.font = '40px monospace'
    c.textAlign = 'center'
    c.fillText('BOILER HALL', 256, 63)
  })
  hall.add(
    Object.assign(new T.Mesh(new T.PlaneGeometry(4.6, 0.87), new T.MeshBasicMaterial({ map: sign })), {
      name: 'hall sign',
    }),
  )
  hall.getObjectByName('hall sign')!.position.set(0, 7.1, 25.79)
  const lights = [
    [-7, 6, 17],
    [7, 6, 17],
    [-6, 6, 4],
    [6, 6, 4],
    [-6, 6, -9],
    [6, 6, -9],
  ].map(([x, y, z]) => {
    const light = new T.PointLight(warm, 72, 21)
    light.position.set(x, y, z)
    hall.add(light)
    return light
  })
  const mist = texture(128, 128, (c) => {
    const gradient = c.createRadialGradient(64, 64, 0, 64, 64, 64)
    gradient.addColorStop(0, '#d1e7f9')
    gradient.addColorStop(0.42, '#9db8cd75')
    gradient.addColorStop(1, '#9db8cd00')
    c.fillStyle = gradient
    c.fillRect(0, 0, 128, 128)
  })
  const vapor = Array.from({ length: 12 }, (_, i) => {
    const item = new T.Sprite(new T.SpriteMaterial({ map: mist, transparent: true, depthWrite: false }))
    item.position.set(((i % 5) - 2) * 3.1, -0.4 + i * 0.19, 1.5 + 1.6 * i)
    item.scale.set(8.3, 2.8, 1)
    hall.add(item)
    return item
  })
  scene.add(hall)
  return (strength: number, progress: number) => {
    if (strength < 0.001) {
      hall.visible = false
      return
    }
    hall.visible = true
    materials.forEach((mat) => {
      mat.opacity = strength
      const translucent = strength < 0.999
      if (mat.transparent !== translucent) {
        mat.transparent = translucent
        mat.needsUpdate = true
      }
      mat.depthWrite = !translucent
    })
    const signMesh = hall.getObjectByName('hall sign') as T.Mesh<T.PlaneGeometry, T.MeshBasicMaterial>
    signMesh.visible = strength > 0.95
    lights.forEach((light) => (light.intensity = 72 * strength))
    vapor.forEach((item, i) => {
      item.position.x = ((i % 5) - 2) * 3.1 + Math.sin(progress * 8 + i) * 1.7
      item.material.opacity = strength * (0.15 + 0.07 * Math.sin(i * 3 + progress * 11))
    })
  }
}
