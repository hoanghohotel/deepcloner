// Rename to playwright.config.ts after adapting start:ci, port and fixtures.
import { defineConfig, devices } from '@playwright/test';
export default defineConfig({
  testDir: './tests/e2e',
  forbidOnly: !!process.env.CI,
  retries: 0,
  workers: process.env.CI ? 2 : undefined,
  reporter: [['list'], ['html', {open: 'never'}]],
  use: {baseURL: 'http://127.0.0.1:3000', trace: 'retain-on-failure', screenshot: 'only-on-failure'},
  webServer: {command: 'npm run start:ci', url: 'http://127.0.0.1:3000', reuseExistingServer: !process.env.CI, timeout: 120000},
  projects: [
    {name: 'desktop-chromium', use: {...devices['Desktop Chrome']}},
    {name: 'desktop-firefox', use: {...devices['Desktop Firefox']}},
    {name: 'desktop-webkit', use: {...devices['Desktop Safari']}},
    {name: 'android', use: {...devices['Pixel 7']}},
    {name: 'iphone', use: {...devices['iPhone 13']}},
    {name: 'ipad', use: {...devices['iPad Mini']}},
  ],
});
