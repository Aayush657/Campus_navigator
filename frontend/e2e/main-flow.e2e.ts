import { expect, test, type Page } from '@playwright/test'
import { ADMIN } from '../playwright.config'

/** The whole community-reporting loop, as users would do it: report a path, approve it, see routes avoid it. */

const routeResponse = (page: Page) =>
  page.waitForResponse((r) => r.url().endsWith('/api/v1/routes') && r.request().method() === 'POST').then((r) => r.json() as Promise<{ route: { segments: string[] } }>)

test('a student reports a blocked path, an admin approves it, and routes go around it', async ({ page, isMobile }) => {
  const student = { name: 'Test Student', email: `student-${Date.now()}@example.com`, password: 'walk-around-42' }

  await page.goto('/')
  const header = page.locator('header')
  await expect(header.getByRole('button', { name: 'Sign in' })).toBeVisible() // the backend is reachable

  // Create an account.
  await header.getByRole('button', { name: 'Sign in' }).click()
  const form = page.locator('form')
  await form.getByRole('button', { name: 'Create account' }).click() // switch to the sign-up form
  await form.getByLabel('Your name').fill(student.name)
  await form.getByLabel('Email').fill(student.email)
  await form.getByLabel('Password').fill(student.password)
  await form.getByRole('button', { name: 'Create account' }).click()
  await expect(header.getByRole('button', { name: student.name })).toBeVisible()
  await page.getByRole('button', { name: /Back to the map/ }).click()

  // Plan a walk between two popular places.
  await page.getByRole('button', { name: 'Main Block' }).click()
  await page.getByRole('button', { name: 'Auditorium' }).click()
  const planned = routeResponse(page)
  await page.getByRole('button', { name: 'Find route' }).click()
  const before = (await planned).route.segments
  expect(before.length).toBeGreaterThan(2)

  // Save it.
  await page.getByLabel('Name for this trip').fill('Main Block to Auditorium')
  await page.getByRole('button', { name: 'Save trip' }).click()
  await expect(page.getByRole('button', { name: /Saved/ })).toBeVisible()

  // Report a path near the middle of the route as blocked, by clicking (on the phone, tapping) it on the map.
  await page.getByRole('button', { name: 'Report a problem' }).click()
  await page.getByRole('button', { name: 'Choose the path on the map' }).click()
  // The paths to pick must sit above buildings (overlay pane) and place markers, or those swallow the taps.
  const z = await page.evaluate(() => ['pick', 'overlay', 'marker'].map((p) => Number(getComputedStyle(document.querySelector(`.leaflet-${p}-pane`)!).zIndex)))
  expect(z[0]).toBeGreaterThan(Math.max(z[1], z[2]))
  // Find a point on a route path that nothing else covers (so it is the path, not a building or marker,
  // that gets the click). Some paths have another mapped right beside them and can't be tapped alone.
  const middleOut = [...before].sort((a, b) => Math.abs(before.indexOf(a) - before.length / 2) - Math.abs(before.indexOf(b) - before.length / 2))
  let blocked = ''
  let spot: { x: number; y: number } | null = null
  for (const seg of middleOut) {
    spot = await page.locator(`path.pick-${seg.replaceAll(':', '-')}`).evaluate((el: SVGPathElement) => {
      const ctm = el.getScreenCTM()!
      for (let i = 1; i < 20; i++) {
        const p = el.getPointAtLength((el.getTotalLength() * i) / 20).matrixTransform(ctm)
        if (document.elementFromPoint(p.x, p.y) === el) return { x: p.x, y: p.y }
      }
      return null
    })
    if (spot) {
      blocked = seg
      break
    }
  }
  if (!spot) throw new Error('no path of the route can be clicked on the map')
  await (isMobile ? page.touchscreen.tap(spot.x, spot.y) : page.mouse.click(spot.x, spot.y))
  await expect(page.getByText(`Path ${blocked} selected`)).toBeVisible()
  await page.getByLabel('Describe it').fill('Dug up for new pipes, fenced off.')
  await page.getByRole('button', { name: 'Send report' }).click()
  await expect(page.getByText('An administrator will check it')).toBeVisible()
  await page.getByRole('button', { name: /Back to the map/ }).first().click()

  // Sign out, sign in as the administrator, approve the report.
  await header.getByRole('button', { name: student.name }).click()
  await page.getByRole('button', { name: 'Sign out' }).click()
  await form.getByLabel('Email').fill(ADMIN.email)
  await form.getByLabel('Password').fill(ADMIN.password)
  await form.getByRole('button', { name: 'Sign in' }).click()
  const report = page.locator('li').filter({ hasText: 'Dug up for new pipes' })
  await report.getByRole('button', { name: 'Approve' }).click()
  await expect(page.getByText('Approved: still in force')).toBeVisible()

  // Back on the map the route is planned again, and avoids the closed path.
  const replanned = routeResponse(page)
  await page.getByRole('button', { name: /Back to the map/ }).click()
  const after = (await replanned).route.segments
  expect(after).not.toContain(blocked)
  await expect(page.getByText('1 closed path avoided.')).toBeVisible()

  // The path is fixed: the admin lifts the closure (which also leaves the database as the next test expects).
  await header.getByRole('button', { name: 'Administrator' }).click()
  await page.getByRole('button', { name: 'Mark fixed' }).click()
  await expect(page.getByText('Approved: still in force')).toBeHidden()
})
