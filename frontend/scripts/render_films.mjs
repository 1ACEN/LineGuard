import { chromium } from 'playwright'
import { createServer } from 'vite'
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import { once } from 'node:events'

const server = await createServer({ server: { host: '127.0.0.1', port: 0 } })
await server.listen()
const browser = await chromium.launch({
  channel: process.platform === 'win32' ? 'chrome' : undefined,
  args: ['--enable-unsafe-swiftshader'],
})
const width = 960
const height = 540
const fps = 24
try {
  await mkdir('public/media', { recursive: true })
  const page = await browser.newPage({ viewport: { width, height } })
  await page.goto(server.resolvedUrls.local[0] + '__film-capture.html')
  page.on('pageerror', (error) => console.error(error.message))
  for (const [shot, seconds] of [
    ['opening', 14],
    ['closing', 10],
  ]) {
    await page.evaluate(
      async ({ shot, width, height }) => {
        const path = '/src/scene.ts'
        const { mount } = await import(path)
        document.body.innerHTML = '<div><canvas></canvas></div>'
        document.body.style.margin = '0'
        document.body.style.background = '#15191d'
        const canvas = document.querySelector('canvas')
        canvas.style.cssText = 'display:block;width:' + width + 'px;height:' + height + 'px'
        const view = {
          phase: 0,
          yaw: 0,
          tilt: 0,
          paused: true,
          sensor: 0,
          cinematic: { scene: shot, progress: 0 },
        }
        window.finishShot?.()
        window.finishShot = mount(canvas, false, view, () => {}, true)
        const frame = document.createElement('canvas')
        frame.width = width
        frame.height = height
        const ctx = frame.getContext('2d')
        window.drawFrame = async (p, type) => {
          view.cinematic.progress = p
          await new Promise((resolve) => requestAnimationFrame(resolve))
          ctx.fillStyle = '#15191d'
          ctx.fillRect(0, 0, width, height)
          ctx.drawImage(canvas, 0, 0, width, height)
          return frame.toDataURL(type, 0.91).split(',')[1]
        }
      },
      { shot, width, height },
    )
    const encode = spawn(
      'ffmpeg',
      [
        '-hide_banner',
        '-loglevel',
        'warning',
        '-y',
        '-f',
        'image2pipe',
        '-framerate',
        String(fps),
        '-c:v',
        'mjpeg',
        '-i',
        'pipe:0',
        '-an',
        '-pix_fmt',
        'yuv420p',
        '-g',
        '12',
        '-c:v',
        'libx264',
        '-crf',
        '21',
        '-preset',
        'fast',
        '-movflags',
        '+faststart',
        'public/media/' + shot + '.mp4',
        '-an',
        '-pix_fmt',
        'yuv420p',
        '-g',
        '12',
        '-c:v',
        'libvpx-vp9',
        '-b:v',
        '0',
        '-crf',
        '30',
        '-deadline',
        'good',
        '-cpu-used',
        '4',
        'public/media/' + shot + '.webm',
      ],
      { stdio: ['pipe', 'inherit', 'inherit'] },
    )
    const completed = once(encode, 'exit')
    for (let i = 0; i < seconds * fps; i++) {
      const progress = i / (seconds * fps - 1)
      const bytes = await page.evaluate((progress) => window.drawFrame(progress, 'image/jpeg'), progress)
      if (!encode.stdin.write(Buffer.from(bytes, 'base64'))) await once(encode.stdin, 'drain')
      if (i === 0 || i === seconds * fps - 1) {
        const still = await page.evaluate(
          (progress) => window.drawFrame(progress, 'image/webp'),
          progress,
        )
        await writeFile(
          'public/media/' + shot + (i === 0 ? '-start' : '-end') + '.webp',
          Buffer.from(still, 'base64'),
        )
      }
      if (i % 48 === 0) console.log(shot, i + '/' + seconds * fps)
    }
    encode.stdin.end()
    const [status] = await completed
    if (status !== 0) throw Error('FFmpeg failed for ' + shot)
  }
} finally {
  await browser.close()
  await server.close()
}
