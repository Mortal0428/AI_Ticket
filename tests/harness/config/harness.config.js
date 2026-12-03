const path = require('path');

/**
 * AI Ticket 系统 Harness 质量护栏全局配置
 */
module.exports = {
  projectRoot: process.env.HARNESS_ROOT
    ? path.resolve(process.env.HARNESS_ROOT)
    : path.resolve(__dirname, '../../..'),

  ignoreDirs: [
    'node_modules',
    'venv',
    '.venv',
    '.git',
    '.agents',
    'dist',
    'screenshots',
    'archive',
    '__pycache__',
    '.pytest_cache',
    '.automation_profile',
    'data'
  ],

  guardrails: {
    noEmoji: true,
    noSecrets: true,
    frontendNoApiKeyRef: true,
    ormComments: true,
    architectureIsolation: true
  },

  directories: {
    frontend: 'frontend',
    backend: 'backend',
    tests: 'tests',
    plans: 'plans',
    docs: 'docs',
    screenshots: 'tests/screenshots'
  },

  ormModelRelPath: 'backend/app/models.py',

  specFiles: [
    { relPath: 'GEMINI.md', role: '组件①&④: 核心执行铁律与项目红线契约' },
    { relPath: 'AGENTS.md', role: '组件②: 研发子 Agent 分工契约' },
    { relPath: 'SKILL.md', role: '组件①&⑤: 通用工程技能与自进化规约' },
    { relPath: 'HARNESS_PITFALLS_AND_LESSONS.md', role: '组件⑤: 高危反模式防退化军规' },
    { relPath: 'docs/requirements.md', role: '组件①: 业务需求规格' },
    { relPath: 'docs/db_schema.md', role: '组件①: 数据库 ORM 契约' },
    { relPath: 'docs/api_spec.md', role: '组件①: API 契约文档' }
  ]
};
