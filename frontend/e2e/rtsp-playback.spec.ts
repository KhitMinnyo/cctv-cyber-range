import { expect, test } from '@playwright/test'

test('browser decodes all 12 RTSP-derived HLS camera feeds', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText(/API CONNECTED/)).toBeVisible()
  await expect(page.locator('video')).toHaveCount(12)
  await page.waitForFunction(() => {
    const videos = Array.from(document.querySelectorAll('video'))
    return videos.length === 12 && videos.every(video => video.readyState >= 2 && video.videoWidth > 0)
  }, { timeout: 60000 })
  await expect(page.locator('.camera-card .rtsp-label.rtsp-ready')).toHaveCount(12)
})

test('stops and restarts a single camera from the dashboard without stopping peers', async ({ page }) => {
  await page.goto('/')
  await page.getByRole('button', { name: 'Open CAM-12 details' }).click()
  await page.getByRole('button', { name: 'Stop RTSP stream' }).click()
  await expect(page.getByText('OFFLINE', { exact: true }).last()).toBeVisible({ timeout: 15000 })
  await expect(page.getByRole('button', { name: 'Open CAM-01 details' })).toContainText('RTSP ONLINE')

  await page.getByRole('button', { name: 'Start RTSP stream' }).click()
  await expect(page.getByRole('button', { name: 'Stop RTSP stream' })).toBeVisible({ timeout: 15000 })
  await expect(page.getByText('RTSP ONLINE').first()).toBeVisible()
})
