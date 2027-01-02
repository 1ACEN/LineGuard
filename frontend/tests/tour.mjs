import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { createServer } from 'vite'

const server = await createServer({ server: { host: '127.0.0.1', port: 0 } })
await server.listen()
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
  channel: process.env.BROWSER_CHANNEL || (process.platform === 'win32' ? 'chrome' : undefined),
  args: ['--enable-unsafe-swiftshader'],
})
const errors = []
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 760 }, reducedMotion: 'reduce' })
  page.on('pageerror', (error) => errors.push(error.message))
  const button = (name) => page.getByRole('button', { name, exact: true })
  const chapter = async (n) => {
    await page.waitForFunction(
      (n) => document.querySelector('canvas').dataset.pose?.startsWith(n + ','),
      n,
    )
    assert.equal(await page.locator('.counter').textContent(), '0' + (n + 1) + '/ 07')
    await page.waitForFunction(
      () => document.querySelector('.marker span').getBoundingClientRect().width > 0,
    )
    const rect = await page.locator('.marker span').boundingBox()
    const { width, height } = page.viewportSize()
    assert.ok(
      rect.x >= 0 && rect.y >= 0 && rect.x + rect.width <= width && rect.y + rect.height <= height,
      'Callout outside viewport at ' + n + ' ' + JSON.stringify(rect),
    )
  }
  await page.goto(new URL('/equipment', server.resolvedUrls.local[0]).href)
  await page.waitForSelector('.ready')
  await chapter(0)
  await button('Open telemetry').click()
  assert.equal(await page.locator('.metric').count(), 7)
  if (!process.env.LINEGUARD_API) {
    const events = [538.29, null, 539].map((value, i) => ({
      data_origin: 'measured_historical_replay',
      dataset_id: 'LG-D01',
      event_time: '2022-03-27T14:28:' + [10, 15, 20][i],
      sensors: { 'TE_8332A.AV_0#': value },
    }))
    await page.route('**/v1/telemetry/events*', (route) => route.fulfill({ json: { events } }))
  }
  await button('Historical replay').click()
  await page.waitForSelector('.archive input')
  assert.match(await page.locator('.archive strong').innerText(), /°C/)
  await page.locator('.archive input').press('ArrowRight')
  if (!process.env.LINEGUARD_API)
    assert.equal(await page.locator('.archive strong').innerText(), 'Missing sample')
  await page.locator('.metric').nth(3).click()
  await page.locator('.marker').getByText('Water level', { exact: false }).waitFor()
  console.log('Telemetry selection and historical replay passed')
  const bounds = await page.locator('canvas').boundingBox()
  const x = bounds.x + bounds.width / 2,
    y = bounds.y + bounds.height / 2
  await page.mouse.move(x, y)
  await page.mouse.down()
  await page.mouse.move(x + 55, y + 15)
  await page.mouse.up()
  await button('Reset view').click()
  for (let machine = 0; machine < 2; machine++) {
    if (machine) {
      await page.setViewportSize({ width: 360, height: 720 })
      await button('Chemical Reactor').click()
      await page.waitForSelector('.ready')
    }
    for (let step = 0; step < 7; step++) {
      await page.locator('.track button').nth(step).click()
      await chapter(step)
      assert.equal(await page.locator('.marker.warning').count(), step === 5 ? 1 : 0)
    }
    await page.keyboard.press('ArrowLeft')
    await chapter(5)
    await page.keyboard.press('Home')
    await chapter(0)
  }
  await button('Open telemetry').click()
  assert.equal(await button('Historical replay').count(), 0)
  await page.keyboard.press('Escape')
  await button('Play tour').click()
  await page.waitForFunction(() => scrollY > 10)
  await button('Pause tour').click()
  const stopped = await page.evaluate(() => scrollY)
  await page.waitForTimeout(300)
  assert.equal(await page.evaluate(() => scrollY), stopped)
  console.log('Both tours, reverse, reset, play and pause passed')
  await page.close()
  const fallback = await browser.newPage({ reducedMotion: 'reduce' })
  await fallback.addInitScript(() => {
    const get = HTMLCanvasElement.prototype.getContext
    HTMLCanvasElement.prototype.getContext = function (name, ...args) {
      return name === 'webgl2' ? null : get.call(this, name, ...args)
    }
  })
  await fallback.goto(new URL('/equipment', server.resolvedUrls.local[0]).href)
  await fallback.getByText('Static view').waitFor()
  await fallback.getByText('Exploded view').click()
  await fallback.waitForFunction(
    () =>
      document.querySelector('.poster')?.src.endsWith('boiler-2.webp') &&
      document.querySelector('.poster').naturalWidth > 0,
  )
  await fallback.getByRole('button', { name: 'Open telemetry' }).click()
  await fallback.route('**/v1/telemetry/events*', (route) => route.fulfill({ status: 503 }))
  await fallback.getByText('Historical replay').click()
  await fallback.getByText('Retry connection').waitFor()
  assert.deepEqual(errors, [])
  console.log('Static view and unavailable archive passed')
} finally {
  await browser.close()
  await server.close()
}
