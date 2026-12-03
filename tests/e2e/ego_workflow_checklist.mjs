/**
 * 四期端到端对抗验收脚本（ego-browser + CDP）：
 * 1. 用户端提交 A1002 工单时验证脱敏 4 步进度条展示与隐私零泄露；
 * 2. 查单验证用户端 4 步公开进度条；
 * 3. 管理端验证 6 步全流程 TodoList（含明确展示分派部门与负责人、工具调用与飞书状态）及更新至已解决后联动；
 * 4. 模拟模型调用失败，验证原工单保存且 Step 2 显式报错，恢复模型通道后重新分析转绿；
 * 5. 验证暗色模式与 390px 移动端自适应（零水平溢出、零 Console/Page Error）并保存实机截图。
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
    throw new Error(`[EGO-WORKFLOW-FAIL] ${msg}`);
  }
}

async function captureShot(page, targetPath) {
  await page.waitForTimeout(300);
  try {
    await page.screenshot({ path: targetPath, fullPage: false });
  } catch {
    const res = await page.cdp('Page.captureScreenshot', { format: 'png' }, { timeout: 15_000 });
    await fs.writeFile(targetPath, Buffer.from(res.data, 'base64'));
  }
}

async function safeClick(page, selector, label) {
  await page.waitForSelector(selector, { state: 'visible', timeout: 15_000 });
  await page.evaluate((sel) => {
    const el = document.querySelector(sel);
    if (el) el.scrollIntoView({ behavior: 'instant', block: 'center', inline: 'nearest' });
  }, selector);
  await page.waitForTimeout(120);
  await page.click(selector, { label });
}

const origConfigResp = await fetch(`${BACKEND_URL}/api/admin/ai-config`);
assert(origConfigResp.ok, '读取初始 AI 配置失败');
const origConfig = await origConfigResp.json();

const task = await taskSpace(`ai-ticket-workflow-${TS}`);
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

  await page.cdp('Emulation.setDeviceMetricsOverride', {
    width: 1440,
    height: 900,
    deviceScaleFactor: 1,
    mobile: false
  });

  // 1. 用户端提交 A1002 工单并校验脱敏 4 步进度条与隐私红线
  await page.goto(BASE_URL, { waitUntil: 'load' });
  await page.waitForSelector('[data-testid="input-customer-name"]', { state: 'visible' });
  await page.evaluate(() => localStorage.clear());
  await page.reload({ waitUntil: 'load' });
  await page.waitForSelector('[data-testid="input-customer-name"]', { state: 'visible' });

  const testEmail = `workflow_${TS.replace(/[^0-9]/g, '').slice(-6)}@example.com`;
  await page.fill('[data-testid="input-customer-name"]', '林检验');
  await page.fill('[data-testid="input-customer-email"]', testEmail);
  await page.fill('[data-testid="input-order-id"]', 'A1002');
  await page.fill('[data-testid="input-description"]', '订单 A1002 银行卡扣款两次，请核实处理。');

  await safeClick(page, '[data-testid="btn-submit-ticket"]', '用户提交工单');
  await page.waitForSelector('[data-testid="customer-submit-stepper"]', { state: 'visible', timeout: 10_000 });
  const submitStepperText = await page.evaluate(
    () => document.querySelector('[data-testid="customer-submit-stepper"]')?.innerText || ''
  );

  await page.waitForSelector('[data-testid="submit-receipt"]', { state: 'visible', timeout: 45_000 });
  const createdTicketNo = (
    await page.evaluate(() => document.querySelector('[data-testid="created-ticket-no"]')?.textContent || '')
  ).trim();
  assert(createdTicketNo.startsWith('TK-'), `应返回合法工单编号，实际: ${createdTicketNo}`);

  // 2. 用户端查单并断言公开 4 步进度条与零内部泄露
  await page.fill('[data-testid="lookup-ticket-no"]', createdTicketNo);
  await page.fill('[data-testid="lookup-email"]', testEmail);
  await safeClick(page, '[data-testid="btn-lookup-ticket"]', '用户查单');
  await page.waitForSelector('[data-testid="customer-lookup-stepper"]', { state: 'visible', timeout: 10_000 });

  const lookupCardText = await page.evaluate(
    () => document.querySelector('[data-testid="customer-lookup-card"]')?.innerText || ''
  );
  const leakedKeywords = ['AI 分析', 'AI 分类', '飞书', '优先级', '售后组', '技术组', '林悦', 'query_payment', 'query_order'];
  for (const kw of leakedKeywords) {
    assert(!submitStepperText.includes(kw), `提交进度条泄露内部词 ${kw}`);
    assert(!lookupCardText.includes(kw), `用户查单卡片泄露内部词 ${kw}`);
  }

  const shotCustomer = pathMod.join(SCREENSHOT_DIR, `${TS}_workflow_customer_light.png`);
  await captureShot(page, shotCustomer);

  // 3. 进入管理端验证 6 步 TodoList 展示与分派信息
  await page.goto(`${BASE_URL}/admin`, { waitUntil: 'load' });
  const rowSelector = `[data-testid="ticket-row-${createdTicketNo}"]`;
  await page.waitForSelector(rowSelector, { state: 'visible', timeout: 15_000 });
  await safeClick(page, rowSelector, '选中新建工单');
  await page.waitForSelector('[data-testid="admin-workflow-checklist"]', { state: 'visible', timeout: 10_000 });

  for (let i = 1; i <= 6; i += 1) {
    await page.waitForSelector(`[data-testid="workflow-step-${i}"]`, { state: 'visible' });
  }

  const step2Text = await page.evaluate(() => document.querySelector('[data-testid="workflow-step-2"]')?.innerText || '');
  const step3Text = await page.evaluate(() => document.querySelector('[data-testid="workflow-step-3"]')?.innerText || '');
  assert(step2Text.includes('query_payment') || step2Text.includes('query_order'), `第2步应展示调用工具名，实际: ${step2Text}`);
  assert(step3Text.includes('售后组') && step3Text.includes('林悦'), `第3步应明确展示售后组与林悦，实际: ${step3Text}`);

  const shotAdmin = pathMod.join(SCREENSHOT_DIR, `${TS}_workflow_admin_light.png`);
  await captureShot(page, shotAdmin);

  // 更新为已解决并填写公开回复，校验 Step 5/6 与计数变化
  await page.evaluate(() => {
    const sel = document.querySelector('[data-testid="edit-status"]');
    if (sel) {
      sel.value = '已解决';
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    }
  });
  await page.fill('[data-testid="edit-public-reply"]', '已核实存在重复扣款，正在为您安排原路退款。');
  await safeClick(page, '[data-testid="btn-save-edit"]', '保存管理员处理结果');
  await page.waitForTimeout(500);
  const countText = await page.evaluate(
    () => document.querySelector('[data-testid="workflow-progress-count"]')?.innerText || ''
  );
  assert(countText.includes('6 / 6'), `办结后 TodoList 应显示 6 / 6 步完成，实际: ${countText}`);

  // 4. 模拟模型断线失败流：切至不存在的本地模型并关闭兜底，验证原工单保存且 Step 2 显式报错
  const failCfgResp = await fetch(`${BACKEND_URL}/api/admin/ai-config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      active_profile: 'ollama',
      ollama_model: '__offline_test_model__',
      enable_ollama_fallback: false
    })
  });
  assert(failCfgResp.ok, `切换至离线测试模型应成功，实际 HTTP ${failCfgResp.status}`);

  await page.goto(BASE_URL, { waitUntil: 'load' });
  await page.fill('[data-testid="input-customer-name"]', '断线测试');
  await page.fill('[data-testid="input-customer-email"]', testEmail);
  await page.fill('[data-testid="input-order-id"]', '');
  await page.fill('[data-testid="input-description"]', '验证模型断线时是否保留原工单并报错');
  await safeClick(page, '[data-testid="btn-submit-ticket"]', '提交断线测试工单');
  await page.waitForSelector('[data-testid="submit-receipt"]', { state: 'visible', timeout: 30_000 });
  const failedTicketNo = (
    await page.evaluate(() => document.querySelector('[data-testid="created-ticket-no"]')?.textContent || '')
  ).trim();

  await page.goto(`${BASE_URL}/admin`, { waitUntil: 'load' });
  const failedRowSel = `[data-testid="ticket-row-${failedTicketNo}"]`;
  await page.waitForSelector(failedRowSel, { state: 'visible', timeout: 15_000 });
  await safeClick(page, failedRowSel, '选中模型失败工单');
  await page.waitForSelector('[data-testid="detail-analysis-error"]', { state: 'visible', timeout: 10_000 });
  const failedStep2Text = await page.evaluate(
    () => document.querySelector('[data-testid="workflow-step-2"]')?.innerText || ''
  );
  assert(
    failedStep2Text.includes('调用失败') && failedStep2Text.includes('原工单已安全保存'),
    `模型失败时 Step 2 应报错并提示原工单保存，实际: ${failedStep2Text}`
  );

  const shotFailed = pathMod.join(SCREENSHOT_DIR, `${TS}_workflow_admin_failed.png`);
  await captureShot(page, shotFailed);

  // 恢复模型通道并验证重新分析成功
  const restoreCfgResp = await fetch(`${BACKEND_URL}/api/admin/ai-config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      active_profile: origConfig.active_profile,
      ollama_model: origConfig.ollama_model,
      enable_ollama_fallback: origConfig.enable_ollama_fallback
    })
  });
  assert(restoreCfgResp.ok, `恢复原模型配置应成功，实际 HTTP ${restoreCfgResp.status}`);

  await safeClick(page, '[data-testid="btn-reanalyze"]', '恢复后重新分析');
  await page.waitForSelector('[data-testid="detail-ai-reason"]', { state: 'visible', timeout: 45_000 });

  // 5. 暗色模式 + 390px 移动端适配校验
  await safeClick(page, '[data-testid="btn-theme-toggle"]', '切换暗色模式');
  await page.cdp('Emulation.setDeviceMetricsOverride', {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    mobile: true
  });
  await page.goto(`${BASE_URL}/admin`, { waitUntil: 'load' });
  await page.waitForTimeout(250);
  await safeClick(page, `[data-testid="ticket-row-${createdTicketNo}"]`, '移动端选中工单进入详情');
  await page.waitForSelector('[data-testid="admin-workflow-checklist"]', { state: 'visible', timeout: 10_000 });

  const overflowCheck = await page.evaluate(() => ({
    scrollWidth: document.documentElement.scrollWidth,
    innerWidth: window.innerWidth
  }));
  assert(
    overflowCheck.scrollWidth <= overflowCheck.innerWidth + 1,
    `390px 移动端存在水平溢出: scrollWidth=${overflowCheck.scrollWidth}, innerWidth=${overflowCheck.innerWidth}`
  );

  const shotMobileDark = pathMod.join(SCREENSHOT_DIR, `${TS}_workflow_admin_mobile_dark.png`);
  await captureShot(page, shotMobileDark);

  const browserErrors = await page.evaluate(() => window.__egoErrors || []);
  assert(browserErrors.length === 0, `检测到浏览器控制台报错: ${JSON.stringify(browserErrors)}`);

  console.log(
    JSON.stringify(
      {
        status: 'PASSED',
        createdTicketNo,
        failedTicketNo,
        countText,
        mobileOverflow: overflowCheck,
        browserErrorsCount: browserErrors.length,
        screenshots: [shotCustomer, shotAdmin, shotFailed, shotMobileDark]
      },
      null,
      2
    )
  );
} finally {
  await fetch(`${BACKEND_URL}/api/admin/ai-config`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      active_profile: origConfig.active_profile,
      ollama_model: origConfig.ollama_model,
      enable_ollama_fallback: origConfig.enable_ollama_fallback
    })
  }).catch(() => {});
  await task.finish({ keep: [] });
}
