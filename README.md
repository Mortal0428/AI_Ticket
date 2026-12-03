# AI Ticket 智能工单管理与自动化系统

基于 **Vue 3 + TypeScript + FastAPI + SQLAlchemy ORM（默认 SQLite WAL 持久化）+ OpenAI 兼容真实大模型 Tool Calling + 独立飞书 Mock 服务** 构建的端到端智能工单流转系统。

核心业务链路：
`客户提交问题 -> AI 分析并按需查询订单 -> 系统分配处理部门 -> 高优先级工单发送飞书通知 -> 管理员处理 -> 客户查看进度`

---

## 一、快速启动步骤（Docker / 本地脚本 / VS Code）

### 方式 A：Docker Compose 一键启动（考官验收标准方式）

#### 1. 配置环境变量
复制模板并在本地生成 `.env`（**密钥仅保存在本地环境变量中，严禁硬编码或提交至代码仓库**）：
```bash
cp .env.example .env
```
编辑 `.env`（后端默认读取 `MODEL_BASE_URL`、`MODEL_API_KEY`、`MODEL_NAME`）：
```dotenv
MODEL_BASE_URL=https://api.xiaomimimo.com/v1
MODEL_API_KEY=你的真实密钥
MODEL_NAME=mimo-v2.6-flash
FEISHU_WEBHOOK_URL=http://mock_feishu:9000/webhook
FEISHU_TIMEOUT_SECONDS=8
OLLAMA_BASE_URL=http://host.docker.internal:11434/v1
DATABASE_URL=sqlite:////app/data/tickets.db
```

#### 2. 构建并启动全部 3 个服务容器
```bash
docker compose up --build
```
若希望在后台运行以便继续在终端执行验收命令，可加 `-d`：
```bash
docker compose up --build -d
```
- **编排结构说明**：
  - `ai-ticket-frontend`（宿主机 `3000` -> 容器 Nginx `80`）：基于多阶段构建（镜像内置 `yarn` + `npmmirror` 加速编译 Vue 3 静态产物），内置 Nginx 将 `/api/` 自动反向代理至后端容器 `http://backend:8000`。
  - `ai-ticket-backend`（宿主机 `8000` -> 容器 `8000`）：FastAPI 业务与大模型 Tool Calling 服务，将 SQLite 数据库挂载到具名卷 `ai_ticket_sqlite_data`（`/app/data/tickets.db`），支持通过 `host.docker.internal` 访问宿主机 Ollama。
  - `ai-ticket-mock-feishu`（宿主机 `9000` -> 容器 `9000`）：独立飞书群机器人 Mock 服务（同时暴露标准 API 与实时可视化监控面板）。

#### 3. 日常运维与重启持久化命令
```bash
# 查看 3 个容器状态与端口映射
docker compose ps

# 查看各容器最新 20 行运行日志
docker compose logs --tail=20

# 停止并移除容器（不加 -v，具名卷 ai_ticket_sqlite_data 中的工单数据完整保留）
docker compose down

# 重新创建并启动容器（数据自动恢复挂载）
docker compose up -d
```

---

### 方式 B：本地一键脚本启动（Windows 免容器开发调试）
自动清理 `3000 / 8000 / 9000` 端口占用、读取 `.env` 并启动全部 3 个服务：
```powershell
# 一键启动全部本地服务（前端更新后可追加 -RebuildFrontend）
.\scripts\start_local.ps1

# 一键停止并释放全部本地端口
.\scripts\stop_local.ps1
```

### 方式 C：VS Code 内直接启动与断点调试
工程已内置 `.vscode/tasks.json` 与 `.vscode/launch.json`：
1. 按 `Ctrl + Shift + P` 运行 `Python: Select Interpreter` 绑定本机 Python 环境；
2. 按 `Ctrl + Shift + P` 运行 `Tasks: Run Task` -> `启动开发全栈服务 (热更新三终端)` 或 `一键启动本地预览全栈`；
3. 按 `F5` 可直接运行 `调试 FastAPI 后端 (8000)` 进行后端源码断点调试。

---

## 二、访问地址与核心功能说明

| 模块 | 访问地址 | 说明 |
| :--- | :--- | :--- |
| **用户端（提交与查询）** | `http://localhost:3000/` | 免登录打开；提交工单、实时 4 步公开进度条、凭“工单编号 + 邮箱”查看问题/状态/公开回复 |
| **管理端（处理工作台）** | `http://localhost:3000/admin` | 免登录打开；查看 AI 分类/优先级/判定依据/工具调用/通知结果、6 步全流程 TodoList、改状态/负责人/回复/重分析/重试通知 |
| **后端 API 文档** | `http://localhost:8000/docs` | FastAPI 自动生成交互式接口文档与健康检查 `GET /api/health` |
| **独立飞书 Mock 9000** | `http://localhost:9000/` | 根路径提供实时告警监控 UI；同时暴露 `POST /webhook`、`GET /messages`、`POST /mode` |

### 角色权限、隐私边界与可解耦设计
1. **双重订单号识别**：客户提交时既可以在独立“订单号”框填写（如 `A1002`），也可以直接写在问题描述正文中（如“订单 A1002 被扣款两次”）。
2. **防双击连点与幂等隔离**：单次点击提交生成唯一 `X-Idempotency-Key` 锁定并发防连点；请求完成后自动轮换新键，**允许提交内容完全相同的新工单**正常建单。
3. **严格前后端物理脱敏**：查询时**必须同时匹配工单编号与提交时邮箱**，否则返回 HTTP 404；用户端 DTO 在后端 Pydantic 层物理剔除 AI 分析、优先级、工具调用、部门/负责人与飞书通知详情。用户端仅展示严格脱敏的 4 步公开进度条，绝不向客户泄露内部过程。
4. **可解耦的本地提交归档侧边栏**：用户端左侧“本地提交归档”在浏览器 `localStorage` 中按“姓名 + 邮箱”归类记录以便快速回查（点击条目仍需走后端编号 + 邮箱核验）；可通过顶部按钮一键隐藏，或使用 URL 参数 `?strict=1`、构建环境变量 `VITE_SHOW_CUSTOMER_HISTORY=false` 彻底关闭。
5. **内置使用说明书与自适应布局**：右上角提供“使用说明”弹窗（含用户端与管理端双标签指引）；支持桌面/移动端自适应、亮/暗双主题平滑切换与滑动窗口分页。

---

## 三、调试所用模型、工具与派单配置

- **调试所用主力服务**：小米 MiMo OpenAI 兼容 API（`https://api.xiaomimimo.com/v1`）
- **默认调试模型**：`mimo-v2.6-flash`（管理端控制台同步支持切换 `mimo-v2.6-pro`、实时探测宿主机 Ollama 已安装模型列表及自定义模型输入与连通性一键探测）
- **断线兜底开关原则**：为确保“模型调用失败时保留原工单并报错”真实可验收，系统**默认关闭 Ollama 自动兜底**，严格按照 `.env` 配置单路调用。
- **预置模拟订单（启动自动初始化，只读查询）**：
  - `A1001`：已发货，1 笔成功支付 ¥199
  - `A1002`：待发货，2 笔成功支付各 ¥299
  - `A9999`：无此订单，工具返回“订单不存在”
- **部门自动分派映射**：
  - `技术问题` -> `技术组`（模拟负责人：陈工）
  - `支付与退款` -> `售后组`（模拟负责人：林悦）
  - `其他` -> `客服组`（模拟负责人：周明）
- **飞书通知策略**：仅高优先级触发通知（含工单编号、摘要、优先级、部门、负责人），后端请求超时设为 `8s`（`<= 10s`）。`success` 永久锁定绝不重发；`failed` 允许手动重试；`unknown`（超时）不自动重发，由管理员核实后再手动处理。

---

## 四、端到端验收与 5 分钟演示操作步骤（按序执行）

> 以下步骤与项目考官验收清单完全一致，可直接作为录制演示视频的标准脚本（演示前建议在管理端控制台确保“启用云端失败时自动切本地 Ollama 兜底”处于关闭状态，或点击“重置回纯净验收基线”）。

### 场景 1：普通产品咨询（低优先级 / 客服组 / 不发通知）
1. 打开用户端 `http://localhost:3000/`，填写姓名、邮箱，订单号留空，问题描述填写：`批量采购有优惠吗？`，点击 **提交工单**（界面展示提交中脱敏 4 步进度条，完成后生成唯一工单编号）。
2. 切换到管理端 `http://localhost:3000/admin` 查看该工单与 **工单全流程 TodoList**：
   - 预期：归入 `其他` -> 分派至 `客服组（周明）`，优先级 `低`，第 4 步显示 `无需通知`，AI 建议不编造具体价格或折扣。

### 场景 2：重复扣款工具核实（`A1002` vs `A1001`）与错邮箱查单拦截
1. 用户端提交第 1 单（订单号框留空，正文填写）：`订单 A1002 被扣款两次，请核实`。
   - 管理端预期：AI 工具调用记录可见 `query_payment` 核实存在 2 笔 ¥299 扣款 -> 归入 `支付与退款` / `售后组（林悦）` / 优先级 `高`；建议为人工核实处理，绝不声称“已完成退款”；6 步 TodoList 第 3 步高亮显示 `已分配至：售后组 · 负责人：林悦`，第 4 步显示 `已发送（锁定）`。
   - 核对 Mock 9000（打开 `http://localhost:9000/` 或运行 `Invoke-RestMethod http://localhost:9000/messages`）：`count` 恰好新增 `1` 条，内容包含工单编号、摘要、优先级、部门和负责人。
2. 用户端提交第 2 单：`A1001 好像被扣了两次钱`。
   - 管理端预期：AI 调用 `query_payment` 核实只有 1 笔 ¥199 支付 -> **不判高优先级**，不触发飞书通知（Mock `count` 不变），建议中明确注明“需人工核实”。
3. 用户端右侧查询卡片验证隐私边界：输入刚才的正确工单编号 + **一个错误的邮箱**，点击查询 -> 预期提示未找到，无法查看他人或错误邮箱关联的工单。

### 场景 3：模型断线保留原工单，恢复后重新分析
1. 打开根目录 `.env`，将 `MODEL_BASE_URL` 临时改为不可达地址：`MODEL_BASE_URL=http://127.0.0.1:1/v1`。
2. 在 PowerShell 运行 `docker compose up -d`（仅重建 `backend` 容器使新环境变量生效，耗时约 1 秒）。
3. 在用户端提交：`订单 A1001 什么时候到？`。
   - 预期：用户端正常建单不丢失；管理端看到该工单已保存且**红色卡片与 TodoList 第 2 步显式报错**。
4. 将 `.env` 改回 `MODEL_BASE_URL=https://api.xiaomimimo.com/v1`，再次执行 `docker compose up -d`。
5. 在管理端选中这张失败工单，点击右上角 **重新分析**：
   - 预期：出现实时自适应进度条并恢复分析成功，调用了 `query_order`，归入 `其他` / `客服组（周明）` / 优先级 `中`，不发通知。

### 场景 4：飞书通知三态锁定、失败重试与超时“结果未知”
1. **终态锁定防重发**：在管理端选中场景 2 已发送成功的 `A1002` 工单，点击 **重新分析** -> 仍为高优先级，但 Mock 9000 消息条数 `count` **保持不变**。
2. **明确失败与手动重试**：
   ```powershell
   # 1) 切换 Mock 9000 为 fail 模式（返回 HTTP 500 且不保存消息）
   Invoke-RestMethod -Method Post -Uri http://localhost:9000/mode -ContentType "application/json" -Body '{"mode":"fail"}'
   ```
   - 在用户端再提交一张 `订单 A1002 被扣款两次` -> 管理端通知状态显示 **发送失败（可重试）**，Mock `count` 不变。
   ```powershell
   # 2) 切回 Mock 9000 为 ok 模式后，在管理端点击该工单的“重试通知”
   Invoke-RestMethod -Method Post -Uri http://localhost:9000/mode -ContentType "application/json" -Body '{"mode":"ok"}'
   ```
   - 管理端点击 **重试通知** -> 状态变为 **已发送成功（锁定）**，Mock `count` 恰好 `+1`。
3. **超时记为“结果未知”**：
   ```powershell
   # 3) 切换 Mock 9000 为 timeout 模式（先保存消息，再延迟 30s 返回，后端超时 8s 截断）
   Invoke-RestMethod -Method Post -Uri http://localhost:9000/mode -ContentType "application/json" -Body '{"mode":"timeout"}'
   ```
   - 用户端提交一张 `订单 A1002 被扣款两次` -> 约 8 秒后完成建单；管理端通知状态显示 **结果未知（需确认）**（不当作成功，也不自动重发）；查看 Mock 9000 消息已新增 1 条。
   ```powershell
   # 4) 验证完毕后切回正常 ok 模式
   Invoke-RestMethod -Method Post -Uri http://localhost:9000/mode -ContentType "application/json" -Body '{"mode":"ok"}'
   ```

### 场景 5：管理员处理与 Docker 重启持久化验证
1. 在管理端选中任意已受理的工单，将状态改选为 `已解决`，填写清晰的公开回复（例如：`已核实重复扣款，正在为您安排原路退款。`），点击 **保存处理结果**（TodoList 更新为 `已完成 6 / 6 步`）。
2. 在 PowerShell 执行停服删容器后再重建（**注意不加 `-v`**）：
   ```powershell
   docker compose down
   docker compose up -d
   ```
3. 刷新管理端 `http://localhost:3000/admin` 与用户端 `http://localhost:3000/`：
   - 预期：管理端全部工单、状态、公开回复与通知记录完好保留；用户端凭工单编号 + 邮箱可查到最新 `已解决` 状态、公开 4 步全绿进度条与管理员公开回复。

---

## 五、系统实机界面截图展示

### 1. 用户端：工单提交、本地归档与严格脱敏 4 步公开进度条
![用户端提交与公开4步进度条](tests/screenshots/2026-12-03_20-14-11_workflow_customer_light.png)

### 2. 管理端：四宫格分诊、6 步全流程 TodoList 与部门负责人展示
![管理端四宫格分诊与6步全流程TodoList](tests/screenshots/2026-12-03_20-14-11_workflow_admin_light.png)

### 3. 容错演示：模型断线调用失败保留原工单与恢复引导
![模型断线原工单保存与错误引导](tests/screenshots/2026-12-03_20-14-11_workflow_admin_failed.png)

### 4. 独立飞书 Mock 9000 实时监控面板
![独立飞书Mock9000实时监控台](tests/screenshots/2026-12-03_19-10-19_03_mock_feishu_9000_ui.png)

### 5. 动态本机 Ollama 探测、通道切换与系统使用说明书
![动态Ollama探测与系统使用说明书](tests/screenshots/2026-12-03_19-45-58_v3_02_guide_admin_and_dynamic_ollama.png)

### 6. 移动端（390px）暗色模式自适应
![移动端390px暗色模式自适应](tests/screenshots/2026-12-03_20-14-11_workflow_admin_mobile_dark.png)

---

## 六、自动化测试与静态门禁命令

### 1. 后端核心与对抗自动化测试（11 项全通过）
```bash
python -m pytest -v tests/backend/test_ticket_system.py
```
- **实测结果**：`11 passed in 17.44s`
- **覆盖场景清单**：
  1. `test_01_notify_success_no_duplicate_on_reanalyze_and_manual_retry`：飞书通知成功终态锁定、重分析及重复重试绝不重发；
  2. `test_02_notify_fail_then_manual_retry_succeeds`：Mock 返回 HTTP 500 记录失败并允许管理员手动重试成功；
  3. `test_03_notify_timeout_marks_unknown_and_no_auto_retry`：Mock 30 秒超时被后端 `<= 8s` 截断记为 `unknown`（结果未知）且不自动重发；
  4. `test_04_public_lookup_privacy_and_wrong_email_rejected`：错误邮箱 404 拦截与用户端响应体零内部字段泄露；
  5. `test_05_idempotency_double_click_vs_same_content_new_ticket`：防连点 `X-Idempotency-Key` 去重 vs 相同内容新提交正常建单；
  6. `test_06_order_tools_readonly_baseline_and_missing_order`：`query_order` / `query_payment` 只读查询 `A1001`/`A1002` 与 `A9999` 不存在提示；
  7. `test_07_model_offline_persists_ticket_then_reanalyze_recovers`：模型离线保留原工单报错并在恢复后重新分析成功；
  8. `test_08_testdata_seed_and_reset_baseline`：仿真测试数据灌入与基线重置；
  9. `test_09_admin_department_ai_reason_and_progress`：部门映射、`ai_reason` 分类依据与进度追踪器；
  10. `test_10_mock_feishu_ui_dashboard_and_contract`：Mock 9000 监控台 UI 与 Webhook 接口契约；
  11. `test_11_dynamic_ollama_models_endpoint`：动态探测本机 Ollama 模型接口。

### 2. 前端生产编译校验
```bash
cd frontend
npm run build
```
- **实测结果**：`vue-tsc --noEmit && vite build` 0 错误通过（61 modules）。

### 3. 工程静态质量护栏（零 Emoji / 零密钥 / ORM 中文注释 / 目录隔离）
```bash
node tests/harness/core/runner.js
```
- **实测结果**：`PASSED`（规范契约 `7` 份、扫描 `64` 个文件、`7` 张 ORM 表与 `67` 个字段 100% 中文 `comment` 校验通过、0 违规）。

### 4. 真实浏览器端到端对抗脚本与截图验证
```powershell
ego-browser nodejs -e "await import('file:///e:/个人项目作品/2026_12_03题/AI Ticket 智能工单系统/tests/e2e/ego_adversarial.mjs')"
ego-browser nodejs -e "await import('file:///e:/个人项目作品/2026_12_03题/AI Ticket 智能工单系统/tests/e2e/ego_scroll_ollama_guide.mjs')"
ego-browser nodejs -e "await import('file:///e:/个人项目作品/2026_12_03题/AI Ticket 智能工单系统/tests/e2e/ego_workflow_checklist.mjs')"
node tests/e2e/playwright_fallback.js
```
- **实测结果**：全部通过，浏览器 0 Console Error / 0 PageError，移动端 `390px` 零水平溢出，用户端 DOM 零内部词泄露。

---

## 七、研发总结（AI 工具、问题修复、投入时间与交付状态）

- **使用的 AI 工具**：Google Antigravity 协同开发，配合自建 Harness 静态护栏、`pytest` 自动化测试套件、`ego-browser` CDP 与 Playwright 实机验证。
- **调试中识别与修复的关键问题**：
  1. **防静默绕过断线验收**：早期若默认开启本地 Ollama 兜底会导致模型断线场景无法暴露错误，已调整为默认单路调用并由管理端控制台显式开关控制。
  2. **连点去重与同内容新单共存**：使用单次提交级 `X-Idempotency-Key` 并于建单后轮换新键、新提交前清空旧回执，同时防止双击产生重复工单且不影响用户后续提交相似问题。
  3. **Mock 超时原子语义**：Mock `timeout` 模式改为“先原子写入已收队列，再等待 30 秒响应”，精准配合后端 8 秒超时形成“已送达但结果未知”的真实工程状态。
  4. **前后端物理脱敏边界**：不仅界面隐藏，后端 `PublicTicketResponse` 从 DTO 序列化层彻底剥离内部字段，用户端新增的 4 步进度条仅消费公开状态。
  5. **容器化构建优化**：定位到 `node:20-alpine` 默认 `npm 10.8.2` 在并发下载解包阶段易卡死，将 [frontend/Dockerfile](frontend/Dockerfile) 切换为镜像内置 `yarn` + `npmmirror` 源并补充前后端 `.dockerignore`，避免 Windows 本地 `node_modules` 与本地 SQLite 文件污染镜像。
  6. **交互细节打磨**：修复桌面端 `html, body { overflow-x: hidden }` 导致的滚轮失灵（改为 `overflow-x: clip`）、增加基于滚动历史均值的阶段进度条、动态探测宿主机 Ollama 模型以及面向管理端的 6 步全流程 TodoList。
- **实际投入时间**：约 5.5 小时（含全栈实现、UX 打磨、Docker 全流程联调与自动化验证）。
- **未完成项**：无。Docker Compose 三容器一键构建部署、`down/up` 持久化及全部 5 项考官验收场景均已实机验证通过。
