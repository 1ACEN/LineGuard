import assert from 'node:assert/strict'
import { chromium } from 'playwright'
import { createServer } from 'vite'
import { readFile } from 'node:fs/promises'

const server = await createServer({ server: { host: '127.0.0.1', port: 0 } })
await server.listen()
const origin = server.resolvedUrls.local[0]
const root = (path) => new URL(path, origin).href
const browser = await chromium.launch({
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
  channel: process.env.BROWSER_CHANNEL || (process.platform === 'win32' ? 'chrome' : undefined),
  args: ['--enable-unsafe-swiftshader'],
})
const captured = JSON.parse(await readFile('public/demo/replay.json', 'utf-8'))
const errors = []
const page = await browser.newPage({ viewport: { width: 1280, height: 820 }, reducedMotion: 'reduce' })
page.on('pageerror', (error) => errors.push(error.message))
const button = (name) => page.getByRole('button', { name, exact: true })
const heading = (name) => page.getByRole('heading', { name, exact: true }).waitFor()

try {
  await page.goto(root('/'))
  await heading('The intelligence behind industry.')
  assert.deepEqual(
    await page.locator('.lg-story>section').evaluateAll((nodes) => nodes.map((node) => node.id)),
    ['intro', 'signals', 'incident', 'impact', 'enter'],
  )
  assert.equal(await page.locator('video').count(), 0)
  await page.locator('#signals button').filter({ hasText: 'Economizer' }).first().click()
  await page
    .locator('#signals .selected-signal code')
    .getByText('AIR_8301A.AV_0#', { exact: true })
    .waitFor()
  assert.match(await page.locator('#signals .selected-signal').innerText(), /Source units unverified/)
  await page.getByRole('link', { name: 'Investigate an alert', exact: true }).click()
  await page.waitForURL(/#incident$/)
  await page.locator('#incident .incident-select select').selectOption(captured.incidents[1].started)
  await page
    .locator('#incident .incident-evidence h4')
    .getByText(captured.incidents[1].subsystem_label)
    .waitFor()
  const storyTest = page
    .locator('#incident')
    .getByRole('button', { name: 'Sensor reliability test', exact: true })
  await storyTest.click()
  await page.locator('#incident .forecast-value').waitFor()
  await page.locator('#incident .interval-value').getByText('Adaptive 90% prediction interval').waitFor()
  await button('+2 °C offset').click()
  await page.locator('#incident').getByText(/A sustained jump was detected/).waitFor()
  assert.equal(await page.locator('#incident .forecast-value').count(), 0)
  await button('Frozen').click()
  await page.locator('#incident').getByText('Guidance suspended', { exact: true }).waitFor()
  assert.equal(await page.locator('#incident .forecast-value').count(), 0)
  await button('Restore historical input').click()
  await page.locator('#incident .forecast-value').waitFor()

  const energy = page.locator('#impact')
  await energy.getByText('₹66.22', { exact: false }).waitFor()
  const alternative = energy.getByLabel(/Alternative efficiency/)
  await alternative.fill('78')
  await energy.getByText('No annual cost difference').waitFor()
  await alternative.fill('70')
  await energy.getByText('Additional annual cost').waitFor()
  await alternative.fill('0')
  assert.equal(await alternative.getAttribute('aria-invalid'), 'true')
  await alternative.fill('83')
  await energy.getByRole('link', { name: 'Open energy workspace' }).click()
  await heading('Energy')
  assert.equal(await page.getByLabel(/Alternative efficiency/).inputValue(), '83')
  await button('Reset').click()
  await page.getByText('₹66.22', { exact: false }).waitFor()
  await page.goBack()
  await page.getByRole('link', { name: 'Enter workspace', exact: true }).click()
  await heading('Overview')
  await page.locator('.forecast-value').waitFor()
  assert.equal(new URL(page.url()).searchParams.get('at'), '300')
  await page.goBack()
  await page.waitForURL(/#enter$/)
  await page.getByRole('link', { name: 'Enter workspace', exact: true }).click()
  await heading('Overview')
  const timestamp = await page.locator('.overview-subsystem time').innerText()
  await button('Step forward five seconds').click()
  await page.waitForURL(/at=301/)
  assert.notEqual(await page.locator('.overview-subsystem time').innerText(), timestamp)
  await page.getByRole('link', { name: 'Predictions', exact: true }).click()
  await heading('Predictions')
  await page.reload()
  await heading('Predictions')
  await page.getByText('Forecast inputs · 24 / 24 readings').waitFor()
  await page.getByRole('link', { name: 'Reliability', exact: true }).click()
  await heading('Reliability')

  if (process.env.LINEGUARD_API) {
    await button('Connect local API').click()
    await page.getByText('Connected replay · LG-D01', { exact: true }).waitFor()
    await page.locator('.forecast-value').waitFor()
    await button('Missing').click()
    await page.getByText('Guidance suspended', { exact: true }).waitFor()
    assert.equal(await page.locator('.forecast-value').count(), 0)
    await button('Restore historical input').click()
    await page.locator('.forecast-value').waitFor()
    await page.getByRole('link', { name: 'Incidents', exact: true }).click()
    await heading('Evidence at the peak')
    assert.ok((await page.locator('.incident-select option').count()) > 3)
    await page.getByRole('link', { name: 'Energy', exact: true }).click()
    const response = await page.request.post(root('/api/calculate/cost'), {
      data: {
        steam_tph: 10,
        enthalpy_rise_kj_kg: 2450,
        current_efficiency: 0.78,
        alternative_efficiency: 0.85,
        fuel_lhv_mj_kg: 25,
        fuel_inr_kg: 8,
        annual_hours: 8000,
        emission_kg_co2_per_kg: null,
      },
    })
    assert.ok(response.ok())
    const output = await response.json()
    assert.equal((output.gross_savings_inr_year / 1e5).toFixed(2), '66.22')
    await page.getByText('Calculation and assumptions', { exact: true }).click()
    await page.getByText(/Calculated by LineGuard API/).waitFor()
    await page.route('**/api/reliability*', (route) => route.fulfill({ status: 503 }))
    await page.getByRole('link', { name: 'Simulation', exact: true }).click()
    await button('Step forward five seconds').click()
    await page.getByText('Connection lost · LG-D01', { exact: true }).waitFor()
    await page.getByText('Guidance suspended', { exact: true }).waitFor()
    await page.unroute('**/api/reliability*')
    await button('Retry connection').click()
    await page.locator('.forecast-value').waitFor()
    await button('Use recorded example').click()
    console.log('Connected source, model, guidance gate, incidents, recovery and cost parity passed')
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto(root('/demo'))
  await heading('Observe')
  await button('Next').click()
  await heading('Simulate')
  await button('Next').click()
  await page.getByText('Guidance suspended', { exact: true }).waitFor()
  await button('Recover').click()
  await button('Restore historical input').click()
  await page.locator('.forecast-value').waitFor()
  await page.getByRole('link', { name: 'Model comparison' }).click()
  await heading('Benchmarks')
  await page.getByText('0.1345 °C', { exact: true }).waitFor()
  assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
  assert.deepEqual(errors, [])
  console.log(
    'Story, recorded replay gating, calculator, route reload, guided demo and mobile layout passed',
  )
  await page.close()

  const cinema = await browser.newPage({ viewport: { width: 1280, height: 820 } })
  await cinema.goto(root('/'))
  assert.equal(await cinema.locator('video').count(), 0)
  await cinema.getByRole('button', { name: 'Play cinematic', exact: true }).click()
  await cinema.waitForFunction(() => document.querySelector('video')?.currentTime > 0.12)
  await cinema.getByRole('button', { name: 'Pause cinematic', exact: true }).click()
  await cinema.waitForFunction(() => document.querySelector('video')?.paused)
  await cinema.getByRole('button', { name: 'Skip intro', exact: true }).click()
  await cinema.waitForFunction(
    () => Math.abs(document.querySelector('#signals').getBoundingClientRect().top - 63) < 20,
  )
  await cinema.evaluate(() => {
    const entry = document.getElementById('enter')
    scrollTo(0, entry.offsetTop + (entry.clientHeight - innerHeight) * 0.42)
  })
  await cinema.waitForFunction(() => document.querySelector('.closing video')?.readyState >= 2)
  assert.ok(
    await cinema.locator('.closing video').evaluate((video) => Math.abs(video.duration - 10) < 0.2),
  )
  console.log('Opening and closing film playback passed')
} finally {
  await browser.close()
  await server.close()
}
