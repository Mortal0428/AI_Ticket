/**
 * 三期专项实机验收脚本：
 * 1. 验证管理端鼠标悬停内容区滚轮可正常滚动整页（window.scrollY > 0）；
 * 2. 验证 Ollama 模型列表自动从当前主机动态探测（非固定列表）；
 * 3. 验证用户端与管理端内置系统使用说明书弹窗及截图。
 */

const pathMod = await import('node:path');
const fs = await import('node:fs/promises');

const BASE_URL = 'http://localhost:3000';
const BACKEND_URL = 'http://127.0.0.1:8000';
const SCREENSHOT_DIR = 'e:/个人项目作品/2026_12_03题/AI Ticket 智能工单系统/tests/screenshots';

const now = new Date();
const pad = (n) => String(n).padStart(2, '0');
const TS = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}_${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}`;

await fs.mkdir(SCREENSHOT_DIR, { recursive: true });

function assert(cond, msg) {
  if (!cond) {
    throw new Error(`[EGO-V3-FAIL] ${msg}`);
  }
}

async function captureShot(page, targetPath) {
  await page.waitForTimeout(280);
  try {
    await page.screenshot({ path: targetPath, fullPage: false });
  } catch {
    const res = await page.cdp('Page.captureScreenshot', { format: 'png' }, { timeout: 15_000 });
    await fs.writeFile(targetPath, Buffer.from(res.data, 'base64'));
  }
}

const task = await taskSpace(`ai-ticket-v3-verify-${TS}`);
const page = task.page('p1');

try {
  await page.cdp('Page.enable');
  await page.cdp('Page.addScriptToEvaluateOnNewDocument', {
    source: `
      window.__egoErrors = [];
      window.addEventListener('error', (e) => window.__egoErrors.push('pageerror: ' + (e.message || e.type)));
      window.addEventListener('unhandledrejection', (e) => window.__egoErrors.push('unhandledrejection: ' + String(e.reason)));
      const origErr = console.error.bind(console);
      console.error = (...args) => {
        window.__egoErrors.push('console.error: ' + args.map(String).join(' '));
        origErr(...args);
      };
    `
  });

  // 1. 灌入仿真数据确保管理端具备充足纵向高度
  await fetch(`${BACKEND_URL}/api/admin/testdata/seed`, { method: 'POST' });

  // 2. 打开用户端并验证用户端系统使用说明书弹窗
  await page.goto(BASE_URL, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="btn-open-guide"]', { state: 'visible' });
  await page.click('[data-testid="btn-open-guide"]', { label: '打开用户端使用说明书' });
  await page.waitForSelector('[data-testid="guide-content-customer"]', { state: 'visible' });
  const shot1 = pathMod.join(SCREENSHOT_DIR, `${TS}_v3_01_guide_customer.png`);
  await captureShot(page, shot1);
  await page.click('[data-testid="btn-close-guide"]', { label: '关闭用户端说明书' });

  // 3. 打开管理端，展开控制台验证动态 Ollama 模型列表与自定义自由输入
  await page.goto(`${BASE_URL}/admin`, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="btn-toggle-control-panel"]', { state: 'visible' });
  await page.click('[data-testid="btn-toggle-control-panel"]', { label: '展开管理端模型控制台' });
  await page.waitForSelector('[data-testid="select-ollama-model"]', { state: 'visible' });

  const ollamaCheck = await page.fetch('/api/admin/ollama/models');
  assert(ollamaCheck.ok, '动态探测 Ollama 接口应成功');
  const ollamaJson = JSON.parse(ollamaCheck.body);
  assert(typeof ollamaJson.reachable === 'boolean' && Array.isArray(ollamaJson.models), '应返回动态探测模型结构');

  await page.fill('[data-testid="input-custom-ollama"]', 'qwen2.5:7b');
  await page.click('text="应用"', { label: '应用自定义Ollama模型' });
  await page.waitForTimeout(300);
  const ollamaOptions = await page.evaluate(() =>
    Array.from(document.querySelectorAll('[data-testid="select-ollama-model"] option')).map((o) => o.textContent?.trim())
  );
  assert(ollamaOptions.includes('qwen2.5:7b'), `应支持自由添加并选中自定义 Ollama 模型，实际: ${JSON.stringify(ollamaOptions)}`);

  // 4. 将鼠标移动到页面主内容区中部（非滚动条上），执行真实 mouse.wheel(0, 600) 校验页面滚动
  const initialY = await page.evaluate(() => window.scrollY);
  await page.mouse.move(640, 480);
  await page.mouse.wheel(0, 600);
  await page.waitForTimeout(350);
  const afterWheelY = await page.evaluate(() => window.scrollY);
  assert(afterWheelY > initialY, `鼠标悬停内容区滚轮应滚动整页，实际 initialY=${initialY}, afterWheelY=${afterWheelY}`);

  // 滚回顶部打开管理端说明书截图
  await page.mouse.wheel(0, -800);
  await page.waitForTimeout(250);
  await page.click('[data-testid="btn-open-guide"]', { label: '打开管理端使用说明书' });
  await page.waitForSelector('[data-testid="guide-content-admin"]', { state: 'visible' });
  const shot2 = pathMod.join(SCREENSHOT_DIR, `${TS}_v3_02_guide_admin_and_dynamic_ollama.png`);
  await captureShot(page, shot2);
  await page.click('[data-testid="btn-close-guide"]', { label: '关闭管理端说明书' });

  const browserErrors = await page.evaluate(() => window.__egoErrors || []);
  assert(browserErrors.length === 0, `检测到浏览器控制台报错: ${JSON.stringify(browserErrors)}`);

  console.log(
    JSON.stringify(
      {
        status: 'PASSED',
        scrollTest: { initialY, afterWheelY },
        ollamaOptions,
        browserErrorsCount: browserErrors.length,
        screenshots: [shot1, shot2]
      },
      null,
      2
    )
  );
} finally {
  await task.finish({ keep: [] });
}
