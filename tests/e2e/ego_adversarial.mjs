/**
 * AI Ticket 系统 ego-browser + page.cdp() 实机对抗审查与全流程双端验收脚本（二期全量版）。
 * 验证：切页进度持久化、同姓名邮箱历史归类与 ?strict=1 解耦、管理端四宫格派单与判定依据、
 * 重新分析实时进度条、滑动窗口分页、Mock 9000 UI、以及 390x844 移动端自适应零溢出。
 */

const pathMod = await import('node:path');
const fs = await import('node:fs/promises');

const BASE_URL = 'http://localhost:3000';
const BACKEND_URL = 'http://127.0.0.1:8000';
const MOCK_URL = 'http://127.0.0.1:9000';
const SCREENSHOT_DIR = 'e:/个人项目作品/2026_12_03题/AI Ticket 智能工单系统/tests/screenshots';

const now = new Date();
const pad = (n) => String(n).padStart(2, '0');
const TS = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}_${pad(now.getHours())}-${pad(now.getMinutes())}-${pad(now.getSeconds())}`;

await fs.mkdir(SCREENSHOT_DIR, { recursive: true });

/**
 * 断言辅助函数。
 *
 * @param {boolean} cond 断言条件
 * @param {string} msg 失败提示消息
 * @returns {void}
 * @route internal://tests/e2e/ego_adversarial.mjs/assert
 * @throws {Error} 条件为假时抛出错误
 */
function assert(cond, msg) {
  if (!cond) {
    throw new Error(`[EGO-ASSERT-FAIL] ${msg}`);
  }
}

/**
 * 调用后端或 Mock HTTP 接口。
 *
 * @param {string} url 目标 URL
 * @param {object} [opts] fetch 配置项
 * @returns {Promise<any>} 解析后的 JSON 响应
 * @route internal://tests/e2e/ego_adversarial.mjs/apiJson
 * @throws {Error} 响应状态非 2xx 时抛出
 */
async function apiJson(url, opts = {}) {
  const r = await fetch(url, opts);
  if (!r.ok) {
    throw new Error(`HTTP ${r.status} @ ${url}: ${await r.text()}`);
  }
  return r.json();
}

/**
 * 稳健截图封装：优先使用 page.screenshot(fullPage)，若遇瞬时挂起则退化为 CDP 截屏。
 *
 * @param {object} page ego-browser Page 实例
 * @param {string} targetPath 截图保存绝对路径
 * @returns {Promise<void>}
 * @route internal://tests/e2e/ego_adversarial.mjs/captureShot
 * @throws {Error} 多次尝试均失败时抛出异常
 */
async function captureShot(page, targetPath) {
  await page.waitForTimeout(300);
  try {
    await page.screenshot({ path: targetPath, fullPage: true });
    return;
  } catch {
    try {
      await page.screenshot({ path: targetPath });
      return;
    } catch {
      const res = await page.cdp('Page.captureScreenshot', { format: 'png' }, { timeout: 15_000 });
      await fs.writeFile(targetPath, Buffer.from(res.data, 'base64'));
    }
  }
}

/**
 * 居中滚动后点击元素，防止 sticky 顶栏遮挡或视口外点击超时。
 *
 * @param {object} page ego-browser Page 实例
 * @param {string} selector 目标选择器
 * @param {string} label 操作标签
 * @returns {Promise<void>}
 * @route internal://tests/e2e/ego_adversarial.mjs/safeClick
 * @throws {Error} 元素不存在或点击失败时抛出
 */
async function safeClick(page, selector, label) {
  await page.waitForSelector(selector, { state: 'visible', timeout: 15_000 });
  await page.evaluate((sel) => {
    const el = document.querySelector(sel);
    if (el) el.scrollIntoView({ block: 'center', inline: 'nearest' });
  }, selector);
  await page.waitForTimeout(120);
  await page.click(selector, { label });
}

const task = await taskSpace(`ai-ticket-v2-adversarial-${TS}`);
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

  await apiJson(`${BACKEND_URL}/api/admin/testdata/reset`, { method: 'POST' });
  await apiJson(`${MOCK_URL}/mode`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ mode: 'ok' })
  });
  await apiJson(`${MOCK_URL}/messages`, { method: 'DELETE' });

  // 1. 打开用户端，清理本地缓存历史后测试“提单等待中切换管理端再切回不丢进度/回执”
  await page.goto(BASE_URL, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="customer-submit-card"]', { state: 'visible' });
  await page.evaluate(() => localStorage.clear());
  await page.reload({ waitUntil: 'load' });
  await page.waitForSelector('[data-testid="customer-submit-card"]', { state: 'visible' });

  await page.fill('[data-testid="input-customer-name"]', '陈客户');
  await page.fill('[data-testid="input-customer-email"]', 'chen@test.com');
  await page.fill('[data-testid="input-description"]', '批量采购有优惠吗？');
  await page.click('[data-testid="btn-submit-ticket"]', { label: '提交场景1工单并切页验证持久化' });

  // 等待进度条出现后立刻切换至管理端，再切回用户端验证状态与回执依然保留
  await page.waitForSelector('[data-testid="analysis-progress-bar"]', { state: 'visible', timeout: 5_000 });
  await safeClick(page, '[data-testid="nav-admin"]', '提交中切换至管理端');
  await page.waitForSelector('[data-testid="admin-ticket-list"]', { state: 'visible', timeout: 10_000 });
  await safeClick(page, '[data-testid="nav-customer"]', '切回用户端验证持久化');
  await page.waitForSelector('[data-testid="submit-receipt"]', { state: 'visible', timeout: 45_000 });

  const ticket1No = (await page.evaluate(() => document.querySelector('[data-testid="created-ticket-no"]')?.textContent?.trim())) || '';
  assert(ticket1No.startsWith('TK-'), `切页回来后应保留唯一工单编号: ${ticket1No}`);

  // 2. 使用同一姓名+邮箱提交第2单（A1002），验证同用户历史侧边栏归类为 2 条
  await page.fill('[data-testid="input-customer-name"]', '陈客户');
  await page.fill('[data-testid="input-customer-email"]', 'chen@test.com');
  await page.fill('[data-testid="input-order-id"]', '');
  await page.fill('[data-testid="input-description"]', '订单 A1002 被扣款两次，请核实');
  await page.click('[data-testid="btn-submit-ticket"]', { label: '提交同用户第2张工单' });
  await page.waitForSelector('[data-testid="submit-receipt"]', { state: 'visible', timeout: 45_000 });
  const ticketA1002No = (await page.evaluate(() => document.querySelector('[data-testid="created-ticket-no"]')?.textContent?.trim())) || '';
  assert(ticketA1002No && ticketA1002No !== ticket1No, '同姓名邮箱第2单应正常生成新编号');

  await page.waitForSelector('[data-testid="history-group-chen@test.com"]', { state: 'visible', timeout: 10_000 });
  const groupCount = await page.evaluate(() => {
    const g = document.querySelector('[data-testid="history-group-chen@test.com"]');
    return g ? g.querySelectorAll('.history-item').length : 0;
  });
  assert(groupCount === 2, `同姓名邮箱侧边栏归类条目数应为 2，实际为 ${groupCount}`);

  // 点击侧边栏第1条历史自动核验查询
  await safeClick(page, `[data-testid="history-item-${ticket1No}"]`, '点击历史侧边栏回查第1单');
  await page.waitForSelector('[data-testid="lookup-result"]', { state: 'visible', timeout: 10_000 });

  const shot1 = pathMod.join(SCREENSHOT_DIR, `${TS}_01_desktop_customer_with_history.png`);
  await captureShot(page, shot1);

  // 验证 ?strict=1 可彻底隐藏解耦侧边栏
  await page.goto(`${BASE_URL}/?strict=1`, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="customer-submit-card"]', { state: 'visible' });
  const sidebarHidden = await page.evaluate(() => document.querySelector('[data-testid="customer-history-sidebar"]') === null);
  assert(sidebarHidden, 'URL 携带 ?strict=1 时必须隐藏历史侧边栏');

  // 3. 验证管理端：四宫格分诊派单总览、判定依据、滑动分页与重新分析进度条
  await page.goto(`${BASE_URL}/admin`, { waitUntil: 'load' });
  await page.waitForSelector(`[data-testid="ticket-row-${ticketA1002No}"]`, { state: 'visible', timeout: 15_000 });
  await safeClick(page, `[data-testid="ticket-row-${ticketA1002No}"]`, '选中A1002工单');
  await page.waitForFunction(
    (expected) => document.querySelector('[data-testid="detail-ticket-no"]')?.textContent?.trim() === expected,
    ticketA1002No,
    { timeout: 10_000 }
  );

  const overviewText = await page.evaluate(() => document.querySelector('[data-testid="detail-triage-overview"]')?.textContent || '');
  assert(overviewText.includes('支付与退款'), `总览应显示分类 支付与退款，实际: ${overviewText}`);
  assert(overviewText.includes('售后组') && overviewText.includes('林悦'), `总览应显示售后组（林悦），实际: ${overviewText}`);

  const reasonText = await page.evaluate(() => document.querySelector('[data-testid="detail-ai-reason"]')?.textContent || '');
  assert(reasonText.length > 10, `应展示清晰的分类与定级判定依据，实际: ${reasonText}`);

  // 点击重新分析验证进度条出现并完成后不重发飞书消息
  await safeClick(page, '[data-testid="btn-reanalyze"]', '触发重新分析观察实时进度条');
  await page.waitForSelector('[data-testid="analysis-progress-bar"]', { state: 'visible', timeout: 8_000 });
  await page.waitForFunction(
    () => !document.querySelector('[data-testid="btn-reanalyze"]')?.hasAttribute('disabled'),
    undefined,
    { timeout: 45_000 }
  );
  const msgsCheck = await apiJson(`${MOCK_URL}/messages`);
  assert(msgsCheck.count === 1, `已成功工单重新分析不应重发，实际 count=${msgsCheck.count}`);

  // 灌入扩展仿真数据体验分页器
  await safeClick(page, '[data-testid="btn-toggle-control-panel"]', '展开模型与派单控制台');
  await safeClick(page, '[data-testid="btn-seed-testdata"]', '灌入仿真测试数据体验分页');
  await page.waitForSelector('[data-testid="pagination-bar"]', { state: 'visible', timeout: 10_000 });
  const shot2 = pathMod.join(SCREENSHOT_DIR, `${TS}_02_desktop_admin_triage_and_pager.png`);
  await captureShot(page, shot2);

  // 4. 访问 Mock 9000 实时监控面板 UI 并截图
  await page.goto(MOCK_URL, { waitUntil: 'load' });
  await page.waitForSelector('#mock-dashboard', { state: 'visible', timeout: 10_000 });
  const mockBody = await page.evaluate(() => document.body.innerText);
  assert(mockBody.includes('Feishu Webhook Mock') && mockBody.includes(ticketA1002No), 'Mock 9000 UI 应实时呈现已收告警内容');
  const shot3 = pathMod.join(SCREENSHOT_DIR, `${TS}_03_mock_feishu_9000_ui.png`);
  await captureShot(page, shot3);

  // 5. 手机端 390x844 自适应视口实测（用户端 + 管理端零横向溢出）
  await page.cdp('Emulation.setDeviceMetricsOverride', {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true
  });

  await page.goto(BASE_URL, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="customer-submit-card"]', { state: 'visible' });
  const mobileCustomerOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert(mobileCustomerOverflow <= 1, `手机端用户端存在横向溢出: ${mobileCustomerOverflow}px`);
  const shot4 = pathMod.join(SCREENSHOT_DIR, `${TS}_04_mobile_customer_390px.png`);
  await captureShot(page, shot4);

  await page.goto(`${BASE_URL}/admin`, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="admin-ticket-list"]', { state: 'visible', timeout: 10_000 });
  const mobileAdminOverflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  assert(mobileAdminOverflow <= 1, `手机端管理端存在横向溢出: ${mobileAdminOverflow}px`);
  const shot5 = pathMod.join(SCREENSHOT_DIR, `${TS}_05_mobile_admin_390px.png`);
  await captureShot(page, shot5);

  const browserErrors = await page.evaluate(() => window.__egoErrors || []);
  assert(browserErrors.length === 0, `检测到浏览器控制台报错: ${JSON.stringify(browserErrors)}`);

  console.log(
    JSON.stringify(
      {
        status: 'PASSED',
        timestamp: TS,
        tickets: { ticket1No, ticketA1002No },
        groupCount,
        mockMessagesCount: msgsCheck.count,
        mobileOverflow: { customer: mobileCustomerOverflow, admin: mobileAdminOverflow },
        browserErrorsCount: browserErrors.length,
        screenshots: [shot1, shot2, shot3, shot4, shot5]
      },
      null,
      2
    )
  );
} finally {
  await task.finish({ keep: [] });
}
