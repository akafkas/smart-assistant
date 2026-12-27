import { defineConfig } from '@playwright/test';

// Ports of their own, so the test never opens or changes a panel you are using.
const PANEL_URL = 'http://localhost:3100';
const API_URL = 'http://localhost:8001';

export default defineConfig({
  testDir: './tests',
  use: { baseURL: PANEL_URL },
  webServer: [
    {
      command: 'poetry run python tests/panel_server.py',
      cwd: '../..',
      env: { LOG_LEVEL: 'WARNING' },
      url: `${API_URL}/ping`,
      reuseExistingServer: false,
    },
    {
      command: 'npm run dev -- --port 3100',
      url: PANEL_URL,
      env: { NEXT_PUBLIC_API_BASE_URL: API_URL },
      reuseExistingServer: false,
    },
  ],
});
