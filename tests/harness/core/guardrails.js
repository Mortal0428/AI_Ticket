const fs = require('fs');
const path = require('path');
const config = require('../config/harness.config');

/**
 * 扫描指定文本内容中是否包含违规的 Emoji 字符
 *
 * @param {string} content 待检测文本内容
 * @param {string} filePath 相对文件路径
 * @returns {{passed: boolean, violation: string | null}} 扫描结果对象
 * @route internal://tests/harness/core/guardrails.js/checkNoEmoji
 * @throws {Error} 当入参类型非法时抛出异常
 */
function checkNoEmoji(content, filePath) {
  if (typeof content !== 'string') {
    throw new Error('checkNoEmoji 入参 content 必须为字符串');
  }
  const emojiRegex = /[\u{1F300}-\u{1F6FF}\u{1F900}-\u{1F9FF}\u{2600}-\u{26FF}\u{2700}-\u{27BF}]/u;
  if (emojiRegex.test(content)) {
    return {
      passed: false,
      violation: `[Emoji-Guard-Fail] 文件 ${filePath} 包含违规 Emoji 字符`
    };
  }
  return { passed: true, violation: null };
}

/**
 * 扫描指定文本内容中是否存在硬编码敏感密钥
 *
 * @param {string} content 待检测代码文本
 * @param {string} filePath 相对文件路径
 * @returns {{passed: boolean, violation: string | null}} 扫描结果对象
 * @route internal://tests/harness/core/guardrails.js/checkNoSecrets
 * @throws {Error} 当入参类型非法时抛出异常
 */
function checkNoSecrets(content, filePath) {
  if (typeof content !== 'string') {
    throw new Error('checkNoSecrets 入参 content 必须为字符串');
  }
  const normalized = filePath.replace(/\\/g, '/');
  if (normalized.endsWith('.example') || normalized.endsWith('.sample') || normalized.endsWith('guardrails.js')) {
    return { passed: true, violation: null };
  }

  const secretPatterns = [
    { pattern: /sk-[a-zA-Z0-9]{24,}/, type: 'OpenAI/兼容平台 API Key' },
    { pattern: /lsv2_pt_[a-zA-Z0-9_]{24,}/, type: 'LangSmith Token' },
    { pattern: /ghp_[a-zA-Z0-9]{24,}/, type: 'GitHub Token' },
    { pattern: /cli_[a-zA-Z0-9]{16,}\s*['"]\s*,\s*['"][a-zA-Z0-9]{25,}['"]/, type: '飞书 AppSecret' }
  ];

  for (const item of secretPatterns) {
    if (item.pattern.test(content)) {
      return {
        passed: false,
        violation: `[Secret-Guard-Fail] 文件 ${filePath} 检测到疑似硬编码敏感凭据 (${item.type})`
      };
    }
  }
  return { passed: true, violation: null };
}

/**
 * 校验前端目录中是否出现模型密钥环境变量或明文引用红线
 *
 * @param {string} content 前端源码文本
 * @param {string} filePath 相对文件路径
 * @returns {{passed: boolean, violation: string | null}} 扫描结果对象
 * @route internal://tests/harness/core/guardrails.js/checkFrontendNoApiKeyRef
 * @throws {Error} 当入参类型非法时抛出异常
 */
function checkFrontendNoApiKeyRef(content, filePath) {
  if (typeof content !== 'string') {
    throw new Error('checkFrontendNoApiKeyRef 入参 content 必须为字符串');
  }
  const normalized = filePath.replace(/\\/g, '/');
  if (!normalized.startsWith('frontend/')) {
    return { passed: true, violation: null };
  }
  if (/MODEL_API_KEY|MIMO_API_KEY|VITE_.*API_KEY/i.test(content)) {
    return {
      passed: false,
      violation: `[Frontend-Key-Guard-Fail] 前端文件 ${filePath} 不得引用或暴露模型 API Key 变量`
    };
  }
  return { passed: true, violation: null };
}

/**
 * 校验 ORM 模型文件中的表级与字段级中文 comment 契约
 *
 * @param {string} schemaPath ORM 模型文件绝对路径
 * @returns {{passed: boolean, message: string}} 校验结果
 * @route internal://tests/harness/core/guardrails.js/verifyOrmCommentsGuard
 * @throws {Error} 当路径类型非法时抛出异常
 */
function verifyOrmCommentsGuard(schemaPath) {
  if (typeof schemaPath !== 'string') {
    throw new Error('verifyOrmCommentsGuard 入参 schemaPath 必须为字符串');
  }
  if (!fs.existsSync(schemaPath)) {
    return {
      passed: false,
      message: `[ORM-Guard-Fail] 找不到模型定义文件: ${schemaPath}`
    };
  }
  const content = fs.readFileSync(schemaPath, 'utf-8');
  const classMatches = content.match(/class\s+\w+\(Base\)/g) || [];
  const tableCommentMatches = content.match(/__table_args__\s*=\s*\{\s*["']comment["']\s*:\s*["'][^"']+["']\s*\}/g) || [];
  const columnMatches = content.match(/mapped_column\(/g) || [];
  const colCommentMatches = content.match(/comment\s*=\s*["'][^"']+["']/g) || [];

  if (classMatches.length === 0) {
    return {
      passed: false,
      message: '[ORM-Guard-Fail] 未检测到继承自 Base 的 ORM 模型类'
    };
  }
  if (tableCommentMatches.length < classMatches.length) {
    return {
      passed: false,
      message: `[ORM-Guard-Fail] ORM 表级 __table_args__ comment 数量 (${tableCommentMatches.length}) 少于模型类数量 (${classMatches.length})`
    };
  }
  if (colCommentMatches.length < columnMatches.length) {
    return {
      passed: false,
      message: `[ORM-Guard-Fail] 检测到存在缺失 comment 的 ORM 字段 (字段数=${columnMatches.length}, 字段注释数=${colCommentMatches.length})`
    };
  }
  return {
    passed: true,
    message: `[ORM-Guard-Passed] ${classMatches.length} 张表与 ${columnMatches.length} 个字段已完整配备中文 comment`
  };
}

/**
 * 校验物理目录隔离拓扑完整性
 *
 * @param {string} rootDir 项目根目录绝对路径
 * @param {object} dirConfig 目录映射配置
 * @returns {{passed: boolean, violations: string[]}} 校验结果
 * @route internal://tests/harness/core/guardrails.js/verifyArchitectureIsolation
 * @throws {Error} 当参数非法时抛出异常
 */
function verifyArchitectureIsolation(rootDir, dirConfig) {
  if (!rootDir || !dirConfig) {
    throw new Error('verifyArchitectureIsolation 入参缺失');
  }
  const violations = [];
  const requiredDirs = [dirConfig.frontend, dirConfig.backend, dirConfig.tests, dirConfig.plans, dirConfig.docs];
  for (const d of requiredDirs) {
    if (d && !fs.existsSync(path.resolve(rootDir, d))) {
      violations.push(`[Architecture-Guard-Fail] 缺失物理隔离目录: ${d}`);
    }
  }
  return {
    passed: violations.length === 0,
    violations
  };
}

/**
 * 执行全部静态合规护栏检查
 *
 * @param {object} [customConfig={}] 自定义覆盖配置
 * @returns {{passed: boolean, totalChecked: number, violations: string[], ormMessage: string}} 汇总结果
 * @route internal://tests/harness/core/guardrails.js/runAllGuardrails
 * @throws {Error} 扫描过程中发生致命 IO 异常时抛出
 */
function runAllGuardrails(customConfig = {}) {
  const activeConfig = Object.assign({}, config, customConfig);
  const rootDir = activeConfig.projectRoot;
  const violations = [];
  let totalChecked = 0;

  if (activeConfig.guardrails.architectureIsolation) {
    const archRes = verifyArchitectureIsolation(rootDir, activeConfig.directories);
    if (!archRes.passed) {
      violations.push(...archRes.violations);
    }
  }

  let ormMessage = '未启用 ORM 检查';
  if (activeConfig.guardrails.ormComments && activeConfig.ormModelRelPath) {
    const ormPath = path.resolve(rootDir, activeConfig.ormModelRelPath);
    const ormRes = verifyOrmCommentsGuard(ormPath);
    ormMessage = ormRes.message;
    if (!ormRes.passed) {
      violations.push(ormRes.message);
    }
  }

  const ignoreDirs = Array.isArray(activeConfig.ignoreDirs) ? activeConfig.ignoreDirs : [];
  const textExts = new Set(['.js', '.mjs', '.ts', '.tsx', '.vue', '.py', '.json', '.md', '.html', '.css', '.yml', '.yaml']);

  /**
   * 递归扫描目录树
   *
   * @param {string} dirPath 当前目录路径
   * @returns {void}
   * @route internal://tests/harness/core/guardrails.js/scanDir
   * @throws {Error} 目录读取失败时抛出异常
   */
  function scanDir(dirPath) {
    if (!fs.existsSync(dirPath)) return;
    const entries = fs.readdirSync(dirPath, { withFileTypes: true });
    for (const entry of entries) {
      const fullPath = path.join(dirPath, entry.name);
      const relPath = path.relative(rootDir, fullPath).replace(/\\/g, '/');

      if (entry.name.startsWith('.') || ignoreDirs.includes(entry.name)) {
        continue;
      }

      if (entry.isDirectory()) {
        scanDir(fullPath);
      } else if (entry.isFile()) {
        const ext = path.extname(entry.name).toLowerCase();
        if (!textExts.has(ext)) {
          continue;
        }
        totalChecked++;
        const content = fs.readFileSync(fullPath, 'utf-8');
        if (activeConfig.guardrails.noEmoji) {
          const r = checkNoEmoji(content, relPath);
          if (!r.passed) violations.push(r.violation);
        }
        if (activeConfig.guardrails.noSecrets) {
          const r = checkNoSecrets(content, relPath);
          if (!r.passed) violations.push(r.violation);
        }
        if (activeConfig.guardrails.frontendNoApiKeyRef) {
          const r = checkFrontendNoApiKeyRef(content, relPath);
          if (!r.passed) violations.push(r.violation);
        }
      }
    }
  }

  scanDir(rootDir);

  return {
    passed: violations.length === 0,
    totalChecked,
    violations,
    ormMessage
  };
}

if (require.main === module) {
  const res = runAllGuardrails();
  console.log(`[Guardrails] Checked ${res.totalChecked} files. ${res.ormMessage}`);
  if (!res.passed) {
    console.error('[Guardrails-FAILED]', res.violations);
    process.exit(1);
  }
  console.log('[Guardrails-PASSED] All static checks passed.');
}

module.exports = {
  checkNoEmoji,
  checkNoSecrets,
  checkFrontendNoApiKeyRef,
  verifyOrmCommentsGuard,
  verifyArchitectureIsolation,
  runAllGuardrails
};
