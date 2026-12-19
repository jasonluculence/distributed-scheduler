const { defineConfig } = require("@playwright/test");
module.exports = defineConfig({
  testMatch: "browser.spec.cjs",
  workers: 1,
  use: {
    baseURL: "http://127.0.0.1:8781",
    launchOptions: process.env.LOCAL_CHROME ? { channel: "chrome" } : {},
  },
  webServer: {
    command: "python -m uvicorn server:app --port 8781",
    url: "http://127.0.0.1:8781/api/health",
    env: { APP_DB: `local/browser-${process.pid}-${Date.now()}.db`, DATABASE_URL: "" },
  },
});
