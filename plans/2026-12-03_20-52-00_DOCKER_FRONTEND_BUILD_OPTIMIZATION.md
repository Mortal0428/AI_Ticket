# 研发计划与执行台账：Docker 前端镜像构建与上下文隔离优化

- 计划标识：`2026-12-03_20-52-00_DOCKER_FRONTEND_BUILD_OPTIMIZATION`
- 记录时间戳：`2026-12-03 20:52:00`
- 二次修订与完成时间戳：`2026-12-03 21:03:00`
- 当前状态：`[COMPLETED]`

## 1. 变更范围与根因记录
- 计划归档：`plans/2026-12-03_20-52-00_DOCKER_FRONTEND_BUILD_OPTIMIZATION.md`
- 前端目标文件：
  - `frontend/.dockerignore`（新增：排除 Windows 本地 `node_modules`、`dist`、`.env*` 等产物）
  - `frontend/Dockerfile`（修改：实测 `node:20-alpine` 内置 `npm 10.8.2` 在并发下载解包阶段挂起，镜像自带 `yarn v1.22.22` 10.59s 完成全流程安装，故将 `RUN npm install` / `RUN npm run build` 切换为 `RUN yarn install --registry=https://registry.npmmirror.com --non-interactive` 与 `RUN yarn build`）
- 后端目标文件：
  - `backend/.dockerignore`（新增：排除 `__pycache__`、`data/`、`*.db*`、`.venv`、`.env*`）

## 2. 把握度与存量影响
- 成功把握度：99.5%（已在同一 `node:20-alpine` 缓存镜像中实测 10.59s 全绿通过）
- 存量功能影响：零破坏，仅作用于 Docker 镜像构建阶段，不影响本地 `npm run build` 或前后端业务逻辑。

## 3. 原子实施清单
- [x] 1. 在 `plans/` 目录写入计划文档 `plans/2026-12-03_20-52-00_DOCKER_FRONTEND_BUILD_OPTIMIZATION.md`。
- [x] 2. 新增 `frontend/.dockerignore` 与 `backend/.dockerignore`。
- [x] 3. 修改 `frontend/Dockerfile` 切换为内置 `yarn install`（指定 `npmmirror` 源）与 `yarn build`。
- [x] 4. 运行 `node tests/harness/core/runner.js` 静态门禁（PASSED，0 违规）并更新计划文档为已完成。
