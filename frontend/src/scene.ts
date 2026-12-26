import * as T from 'three'
import { boiler } from './boiler'
import { reactor } from './reactor'
import { contactPass } from './contact'
import { texture, type Machine } from './parts'
import { boilerHall } from './hall'

export type View = {
  phase: number
  yaw: number
  tilt: number
  paused: boolean
  sensor: number
  cinematic?: { scene: 'opening' | 'closing'; progress: number }
  active?: boolean
  highlight?: string
}

// Long softboxes, roof lights and a warm practical reflected in the pipework.
function studio() {
  const w = 512,
    h = 256
  const data = new Float32Array(w * h * 4)
  for (let y = 0; y < h; y++)
    for (let x = 0; x < w; x++) {
      const a = x / w,
        b = y / h
      const strip = (u: number, v: number, s: number, t: number) =>
        Math.exp(-(((a - u) / s) ** 8 + ((b - v) / t) ** 8))
      const key =
        strip(0.22, 0.65, 0.087, 0.12) * 4 +
        strip(0.71, 0.77, 0.145, 0.046) * 6 +
        strip(0.59, 0.46, 0.018, 0.23) * 3 +
        strip(0.95, 0.59, 0.033, 0.29) * 4 +
        strip(0.13, 0.26, 0.08, 0.035) * 1.8 +
        strip(0.43, 0.62, 0.032, 0.27) * 2.5
      const fill = 0.018 + 0.07 * b + key * 0.84
      const warm = strip(0.8, 0.41, 0.045, 0.16) * 2
      data.set([fill * 0.93 + warm, fill + warm * 0.58, fill * 1.08 + warm * 0.25, 1], 4 * (y * w + x))
    }
  const env = new T.DataTexture(data, w, h, T.RGBAFormat, T.FloatType)
  env.mapping = T.EquirectangularReflectionMapping
  env.needsUpdate = true
  return env
}

const smooth = (t: number, a: number, b: number) => T.MathUtils.smoothstep(t, a, b)
function pose(t: number, values: number[]) {
  const i = Math.min(values.length - 2, Math.floor(t))
  return T.MathUtils.lerp(values[i], values[i + 1], smooth(t, i, i + 1))
}

function effects(model: Machine) {
  const glow = texture(128, 128, (c) => {
    const g = c.createRadialGradient(64, 64, 0, 64, 64, 64)
    g.addColorStop(0, '#fff')
    g.addColorStop(0.25, '#ffffff80')
    g.addColorStop(1, '#ffffff00')
    c.fillStyle = g
    c.fillRect(0, 0, 128, 128)
  })
  const dots = model.anchors.slice(0, 7).map(({ group, point }) => {
    const dot = new T.Sprite(
      new T.SpriteMaterial({
        map: glow,
        color: 0xff942b,
        depthWrite: false,
        blending: T.AdditiveBlending,
      }),
    )
    dot.position.copy(point)
    group.add(dot)
    return dot
  })
  const flows = model.paths.map(({ curve, color, group, speed }) => {
    const trail = new T.Mesh(
      new T.TubeGeometry(curve, Math.ceil(curve.getLength() * 14), 0.023, 6),
      new T.MeshBasicMaterial({ color, transparent: true, depthWrite: false, depthTest: false }),
    )
    trail.renderOrder = 3
    group.add(trail)
    const geo = new T.BufferGeometry()
    const n = Math.ceil(curve.getLength() * 2)
    geo.setAttribute('position', new T.BufferAttribute(new Float32Array(3 * n), 3))
    const motes = new T.Points(
      geo,
      new T.PointsMaterial({
        map: glow,
        color,
        size: 0.19,
        transparent: true,
        depthWrite: false,
        depthTest: false,
        blending: T.AdditiveBlending,
      }),
    )
    motes.renderOrder = 4
    motes.frustumCulled = false
    group.add(motes)
    const p = new T.Vector3()
    return (time: number, amount: number) => {
      trail.visible = motes.visible = amount > 0.01
      if (!trail.visible) return
      trail.material.opacity = amount * (speed > 2 ? 0.29 : 0.8)
      motes.material.opacity = amount
      for (let j = 0; j < n; j++) {
        curve.getPointAt((time * 0.215 * speed + j / n) % 1, p)
        geo.attributes.position.setXYZ(j, p.x, p.y, p.z)
      }
      geo.attributes.position.needsUpdate = true
    }
  })
  // Sweep the physical joint during the wireframe inspection. The alert
  // travels along the outlet or down the drive axis, in assembly space.
  const drum = model.root.getObjectByName('Steam drum')
  const joint = drum ?? model.root.getObjectByName('Upper vessel head')!
  const sweep = new T.Mesh(
    new T.TorusGeometry(drum ? 0.44 : 1.52, 0.025, 8, 80, Math.PI * 1.42),
    new T.MeshBasicMaterial({ color: 0xff932e, depthWrite: false, transparent: true }),
  )
  sweep.position.fromArray(drum ? [2.47, 1.51, 0.68] : [0, 1.26, 0])
  if (drum) sweep.rotation.y = Math.PI / 2
  else sweep.rotation.x = Math.PI / 2
  sweep.renderOrder = 3
  joint.add(sweep)
  const alertPath = model.paths.find((p) => p.group.name === 'Steam outlet')
  const warningLight = new T.Sprite(
    new T.SpriteMaterial({
      map: glow,
      color: 0xff2807,
      depthWrite: false,
      depthTest: false,
      blending: T.AdditiveBlending,
    }),
  )
  warningLight.scale.setScalar(0.74)
  warningLight.renderOrder = 4
  const source = alertPath?.group ?? model.root.getObjectByName('Agitator motor')!
  source.add(warningLight)
  const vapor: T.Sprite[] = []
  if (drum) {
    const outlet = model.root.getObjectByName('Steam outlet')!
    for (let i = 0; i < 11; i++) {
      const sprite = new T.Sprite(
        new T.SpriteMaterial({ map: glow, depthWrite: false, color: 0xd6eaff }),
      )
      outlet.add(sprite)
      vapor.push(sprite)
    }
  }
  return (time: number, amount: number, alarm: number, wire: number, sensor: number) => {
    sweep.visible = wire > 0.05
    sweep.material.opacity = wire
    sweep.rotation.z = time * 1.6
    warningLight.visible = alarm > 0.01
    const phase = (time * 0.85) % 1
    warningLight.material.opacity = alarm * Math.sin(phase * Math.PI)
    if (alertPath) alertPath.curve.getPointAt(phase, warningLight.position)
    else warningLight.position.set(0, 3.31 - 0.97 * phase, 0.34)
    flows.forEach((move) => move(time, amount))
    dots.forEach((dot, i) => {
      const warning = alarm > 0.05 && model.parts.some((p) => p.group === dot.parent && p.alarm)
      dot.material.color.set(warning ? 0xff1704 : 0xff9c34)
      dot.scale.setScalar(warning ? 0.5 + alarm * 0.6 : i === sensor ? 0.32 : 0.12)
      dot.material.opacity = warning ? alarm : 0.82
    })
    vapor.forEach((sprite, i) => {
      const t = (time * 0.42 + i / 11) % 1
      sprite.position.set(
        -1.02 + 0.17 * Math.sin(t * 5 + i * 0.73),
        2.86 + t * t * 0.31,
        -1.28 - t * 1.66,
      )
      sprite.scale.setScalar(0.25 + t * 0.98)
      sprite.material.opacity = Math.sin(t * Math.PI) * 0.044 * (1 - wire)
    })
  }
}

export function mount(
  canvas: HTMLCanvasElement,
  isReactor: boolean,
  view: View,
  onReady: () => void,
  capture = false,
) {
  const context = canvas.getContext('webgl2', {
    alpha: true,
    preserveDrawingBuffer: capture,
    antialias: true,
    powerPreference: 'high-performance',
  })
  if (!context) return null
  const renderer = new T.WebGLRenderer({ canvas, context, alpha: true, antialias: true })
  const scene = new T.Scene()
  const camera = new T.PerspectiveCamera(27, 1, 0.1, 80)
  scene.environment = studio()
  renderer.toneMapping = T.ACESFilmicToneMapping
  renderer.toneMappingExposure = 0.88
  const contacts =
    renderer.extensions.has('EXT_color_buffer_float') && renderer.capabilities.maxSamples >= 4
      ? contactPass(renderer)
      : null
  renderer.shadowMap.enabled = true
  renderer.shadowMap.type = T.PCFShadowMap
  const model = isReactor ? reactor() : boiler()
  const hall = view.cinematic ? boilerHall(scene) : null
  const fx = effects(model)
  scene.add(model.root)
  const key = new T.DirectionalLight(0xfff4e4, 1.8)
  key.position.set(-3, 7, 4)
  key.castShadow = true
  key.shadow.mapSize.set(1024, 1024)
  Object.assign(key.shadow.camera, { left: -6, right: 6, bottom: -6, top: 6, near: 0.1, far: 21 })
  key.shadow.bias = -0.00035
  key.shadow.normalBias = 0.021
  key.shadow.radius = 2
  const rim = new T.DirectionalLight(0xb7d5ff, 3.1)
  rim.position.set(3, 3, -4)
  const furnace = new T.PointLight(0xff6109, 1.9, 3)
  furnace.position.set(0.55, -0.64, 1.02)
  scene.add(key, rim, new T.HemisphereLight(0xf2f8ff, 0x686873, 0.22))
  if (!isReactor) scene.add(furnace)
  const initial = model.parts.map((part) =>
    part.solids.map(({ material: m }) => ({
      opacity: m.opacity,
      shadow: !m.transparent,
    })),
  )
  let w = 0,
    h = 0,
    dirty = true,
    req = 0,
    prev = 0,
    time = 0,
    first = true
  let slowFrames = 0,
    quality = 1
  function resize() {
    w = canvas.clientWidth
    h = canvas.clientHeight
    if (!w || !h) return
    renderer.setPixelRatio(Math.min(devicePixelRatio, 1.6, 1600 / w) * quality)
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
    dirty = true
  }
  const observer = new ResizeObserver(resize)
  observer.observe(canvas)
  resize()

  const markers = Array.from(canvas.parentElement!.querySelectorAll<HTMLElement>('[data-anchor]'))
  const marker = canvas.parentElement!.querySelector<HTMLElement>('.marker')
  const target = new T.Vector3()
  function draw(ms: number) {
    req = requestAnimationFrame(draw)
    if (!w || !h || document.hidden || view.active === false) return
    const delta = Math.min(0.5, (ms - prev) / 1000)
    const { phase: t, yaw, tilt, paused, sensor } = view
    const state = [
      t,
      yaw,
      tilt,
      sensor,
      ...(view.cinematic ? [view.cinematic.progress] : []),
      ...(view.highlight ? [view.highlight] : []),
    ].join()
    if (!dirty && canvas.dataset.pose === state && (paused || ms - prev < 32)) return
    if (!paused && quality === 1 && !first) {
      slowFrames = delta > 0.065 ? slowFrames + 1 : 0
      if (slowFrames >= 9) {
        quality = 0.72
        resize()
      }
    }
    const moved = dirty || canvas.dataset.pose !== state
    canvas.dataset.pose = state
    prev = ms
    dirty = false
    if (!paused) time += delta
    const open = pose(t, [0, 1, 0.32, isReactor ? 0.69 : 0.08, 0, 0.12, 0])
    const spread = pose(t, [0, 0, 1, 0, 0.24, 0.43, 0])
    const flow = pose(t, [0, 0, 0, 1, 0, 0, 0])
    let wire = pose(t, [0, 0, 0, 0, 1, 0, 0])
    const alarm = smooth(t, 4.5, 4.88) * (1 - smooth(t, 5.12, 5.5)) * (0.72 + 0.28 * Math.sin(time * 5))
    const az =
      pose(
        t,
        isReactor
          ? [0.46, -0.39, 0.55, 1.14, 2.65, 5.97, 6.743]
          : [0.64, 0.92, 1.13, 0.52, 2.48, 6.04, 6.923],
      ) + yaw
    const el = pose(t, [0.22, 0.09, 0.31, 0.13, 0.4, 0.24, 0.22]) + tilt
    const height = isReactor
      ? pose(t, [7.62, 9.08, 12.8, 8.18, 8.95, 9.91, 7.62])
      : pose(t, [6.96, 7.58, 10.1, 7.16, 8.71, 8.34, 6.96])
    const width = isReactor
      ? pose(t, [5, 7, 8.3, 5.5, 5.5, 5.5, 5])
      : pose(t, [7.24, 9.32, 11, 7.32, 7.25, 7.18, 7.24])
    const orbitMargin = Math.min(1, Math.abs(tilt) * 2 + Math.abs(yaw) * 0.25)
    const distance =
      Math.max(
        height + orbitMargin * 1.45,
        (width + orbitMargin * 0.5 + Math.max(0, t - 3) * spread) / camera.aspect,
      ) /
      (2 * Math.tan((camera.fov * Math.PI) / 360))
    const center = isReactor ? 0.15 + spread * 0.39 + open * 0.31 : 0.125 + spread * 0.24 + open * 0.19
    camera.position.set(
      Math.sin(az) * Math.cos(el) * distance,
      Math.sin(el) * distance + center,
      Math.cos(az) * Math.cos(el) * distance,
    )
    camera.lookAt(0, center, 0)
    if (view.cinematic && hall) {
      const { scene: shot, progress: p } = view.cinematic
      const wide =
        shot === 'opening'
          ? 1 - smooth(p, 0.57, 1)
          : smooth(p, 0, 0.22) * (1 - smooth(p, 0.24, 0.86)) * 0.39
      const camOrigin = camera.position.clone()
      if (shot === 'opening') {
        const approach = smooth(p, 0, 0.49)
        const cut = smooth(p, 0.43, 0.59)
        const exterior = new T.Vector3(
          T.MathUtils.lerp(-22, 0, approach),
          T.MathUtils.lerp(9, 1.5, approach),
          T.MathUtils.lerp(65, 27, approach),
        )
        const interior = new T.Vector3(2.7, 2.1, 22)
        exterior.lerp(interior, cut).lerp(camOrigin, smooth(p, 0.57, 1))
        camera.position.copy(exterior)
        camera.lookAt(
          T.MathUtils.lerp(-3, 0, smooth(p, 0.35, 0.93)),
          center + 3.3 * (1 - smooth(p, 0, 0.42)),
          10 * (1 - smooth(p, 0.38, 0.66)),
        )
      } else {
        camera.position.multiplyScalar(1 + wide * 0.6)
        camera.lookAt(0, center, 0)
        wire = smooth(p, 0.19, 0.46) * (1 - smooth(p, 0.51, 0.83))
      }
      hall(wide, p)
      scene.fog = wide > 0.001 ? new T.FogExp2(0x262f39, 0.027 * wide) : null
      if (capture) canvas.dataset.progress = String(p)
    }
    furnace.intensity = 1.65 + Math.sin(time * 6) * 0.16 + flow * 2
    for (const [i, part] of model.parts.entries()) {
      const { group, solids, lines } = part
      group.position.copy(part.spread).multiplyScalar(spread).addScaledVector(part.open, open)
      if (group.name.startsWith('Impeller')) group.rotation.y = time * 2.7
      const fade = 1 - (1 - part.fade) * Math.max(open, spread * 0.38, flow, wire)
      solids.forEach((mesh, j) => {
        const material = mesh.material
        const base = initial[i][j]
        material.opacity = base.opacity * fade * (1 - wire * 0.93) * (1 - flow * 0.6)
        if (group.name === 'Liquid volume') material.opacity *= flow
        const translucent = material.opacity < 0.995
        if (material.transparent !== translucent) {
          material.transparent = translucent
          material.needsUpdate = true
        }
        material.depthWrite = !translucent || (wire > 0.52 && part.fade === 1 && base.shadow)
        if (mesh.castShadow !== (base.shadow && fade > 0.5))
          solids[j].castShadow = base.shadow && fade > 0.5
        if (part.alarm && material instanceof T.MeshStandardMaterial) {
          material.emissive.setRGB(alarm * 2.5, 0.014 * alarm, 0.002 * alarm)
        }
        if (view.highlight !== undefined && material instanceof T.MeshStandardMaterial) {
          const gain = group.name === view.highlight ? 0.34 : 0
          material.emissive.setRGB(gain, gain * 0.12, 0.004 * gain)
        }
      })
      for (const line of lines) {
        line.visible = wire > 0.005
        line.renderOrder = 2
        ;(line.material as T.LineBasicMaterial).opacity = wire * (part.fade < 1 ? 0.26 : 0.79)
      }
    }
    fx(time, flow, alarm, wire, sensor)
    renderer.shadowMap.needsUpdate = moved
    renderer.shadowMap.autoUpdate = false
    if (contacts && quality === 1) contacts.draw(scene, camera)
    else renderer.render(scene, camera)
    function position(element: HTMLElement, index: number) {
      const { group, point } = model.anchors[index]
      target.copy(point).applyMatrix4(group.matrixWorld).project(camera)
      element.style.left = (target.x + 1) * 50 + '%'
      element.style.top = (1 - target.y) * 50 + '%'
      const rightSpace = (w * (1 - target.x)) / 2
      const space = innerWidth <= 850 ? 145 : Math.max(252, w * 0.32)
      element.toggleAttribute(
        'data-flip',
        rightSpace < space || (target.x < -0.14 && w - rightSpace > space + 38),
      )
      element.toggleAttribute('data-below', (h * (1 - target.y)) / 2 < 60)
    }
    if (marker) position(marker, sensor)
    markers.forEach((element) => position(element, Number(element.dataset.anchor)))
    if (first) {
      first = false
      onReady()
    }
  }
  req = requestAnimationFrame(draw)
  return () => {
    observer.disconnect()
    cancelAnimationFrame(req)
    scene.traverse((obj) => {
      if (
        obj instanceof T.Mesh ||
        obj instanceof T.LineSegments ||
        obj instanceof T.Points ||
        obj instanceof T.Sprite
      ) {
        obj.geometry.dispose()
        obj.material.map?.dispose()
        obj.material.dispose()
      }
    })
    scene.environment?.dispose()
    contacts?.dispose()
    key.shadow.dispose()
    renderer.dispose()
  }
}
