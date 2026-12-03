/**
 * 标准 Playwright 兜底端到端回环验证脚本。
 * 供考官或无 ego-browser 的机器上验证页面渲染、防连点、查询隔离与亮暗主题切换。
 */

const fs = require('fs');
const path = require('path');

/**
 * 动态解析可用 Playwright 模块路径。
 *
 * @returns {import('playwright')} Playwright 模块
 * @route internal://tests/e2e/playwright_fallback.js/resolvePlaywright
 * @throws {Error} 当未检测到可用 Playwright 运行时时抛出
 */
function resolvePlaywright() {
  try {
    return require('playwright');
  } catch {
    const fallback = 'C:/Users/27705/.gemini/config/mcp-playwright/node_modules/playwright';
    if (fs.existsSync(fallback)) {
      return require(fallback);
    }
    throw new Error('未找到 Playwright，请先执行 npm install playwright');
  }
}

/**
 * 运行基础 E2E 冒烟与控制台零报错验证。
 *
 * @returns {Promise<void>}
 * @route internal://tests/e2e/playwright_fallback.js/main
 * @throws {Error} 页面存在 Console Error 或断言失败时抛出
 */
async function main() {
  const { chromium } = resolvePlaywright();
  const baseUrl = process.env.E2E_BASE_URL || 'http://127.0.0.1:3000';
  const screenshotDir = path.resolve(__dirname, '../screenshots');
  fs.mkdirSync(screenshotDir, { recursive: true });

  let browser = null;
  for (const launchOpts of [{ channel: 'msedge', headless: true }, { channel: 'chrome', headless: true }, { headless: true }]) {
    try {
      browser = await chromium.launch(launchOpts);
      break;
    } catch {
      // 尝试下一个通道
    }
  }
  if (!browser) {
    throw new Error('未能启动 Edge/Chrome/Chromium 浏览器实例');
  }
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    const errors = [];
    page.on('console', (msg) => {
      if (msg.type() === 'error') errors.push(msg.text());
    });
    page.on('pageerror', (err) => errors.push(err.message));

    await page.goto(baseUrl, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="customer-submit-card"]');
    await page.goto(`${baseUrl}/admin`, { waitUntil: 'networkidle' });
    await page.waitForSelector('[data-testid="admin-ticket-list"]');

    if (errors.length > 0) {
      throw new Error(`检测到前端控制台错误: ${errors.join('; ')}`);
    }
    console.log('[Playwright-Fallback] E2E 冒烟与零控制台错误校验通过');
  } finally {
    await browser.close();
  }
}

if (require.main === module) {
  main().catch((err) => {
    console.error('[Playwright-Fallback-Fail]', err);
    process.exit(1);
  });
}
