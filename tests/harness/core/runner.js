const fs = require('fs');
const path = require('path');
const config = require('../config/harness.config');
const { runAllGuardrails } = require('./guardrails');

/**
 * 校验项目核心治理与契约文档完整性
 *
 * @param {string} rootDir 项目根目录绝对路径
 * @param {Array<{relPath: string, role: string}>} specList 规范文件清单
 * @returns {Array<{file: string, size: number, role: string}>} 核验通过列表
 * @route internal://tests/harness/core/runner.js/verifySpecFiles
 * @throws {Error} 任意核心文件缺失或为空时抛出异常
 */
function verifySpecFiles(rootDir, specList) {
  const results = [];
  for (const item of specList) {
    const fullPath = path.resolve(rootDir, item.relPath);
    if (!fs.existsSync(fullPath)) {
      throw new Error(`[Harness-Assert-Fail] 核心契约文件缺失: ${item.relPath}`);
    }
    const size = fs.statSync(fullPath).size;
    if (size === 0) {
      throw new Error(`[Harness-Assert-Fail] 核心契约文件内容为空: ${item.relPath}`);
    }
    results.push({ file: item.relPath, size, role: item.role });
  }
  return results;
}

/**
 * 执行 Harness 全量静态自检
 *
 * @returns {{specCount: number, totalChecked: number, ormMessage: string}} 执行摘要
 * @route internal://tests/harness/core/runner.js/runHarnessRunner
 * @throws {Error} 任意断言失败时抛出异常
 */
function runHarnessRunner() {
  const specs = verifySpecFiles(config.projectRoot, config.specFiles);
  const guard = runAllGuardrails();
  if (!guard.passed) {
    throw new Error(`[Harness-Runner-Fail] 静态护栏扫描未通过:\n${guard.violations.join('\n')}`);
  }
  return {
    specCount: specs.length,
    totalChecked: guard.totalChecked,
    ormMessage: guard.ormMessage
  };
}

if (require.main === module) {
  try {
    const summary = runHarnessRunner();
    console.log(`[Harness-Runner] 规范文件=${summary.specCount}, 扫描文件=${summary.totalChecked}, ${summary.ormMessage}`);
    console.log('[Harness-Runner] PASSED');
  } catch (err) {
    console.error(err.message);
    process.exit(1);
  }
}

module.exports = {
  verifySpecFiles,
  runHarnessRunner
};
