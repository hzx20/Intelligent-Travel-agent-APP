# 智能旅行助手

用 Vue 3 和 FastAPI 做的旅行行程规划工具。首页可以手动创建行程、复制精选路线，或从攻略预览中选择安排导入。游客行程存于当前浏览器。登录后新建的行程保存到账户，可在刷新或换设备登录后读取。

## 当前入口

| 路由 | 功能 |
|---|---|
| `/` | 推荐轮播、目的地搜索、我的行程、攻略导入 |
| `/me` | 注册、登录、修改昵称和退出 |
| `/trips/…` | 新建、精选详情、已有行程编辑，按日期查看安排和路线 |
| `/spots`、`/spots/:id` | 地点搜索、景点详情和收藏 |
| `/guides/:id`、`/admin` | 攻略详情和管理员后台 |

导入支持粘贴攻略正文或预览受支持的链接，保存前可核对内容。首页和导入目标选择器首批加载 12 条账号行程摘要，较早的行程可继续加载。部分精选路线含待核实地点，驾车导航要求已核实的起讫坐标。旧前端地址会返回首页，兼容的后端 AI 规划接口继续提供澄清、生成、任务轮询和历史记录。

## 本地启动

在仓库根目录用 PowerShell 建立后端环境。

```powershell
python -m venv backend\.venv
.\backend\.venv\Scripts\python -m pip install -r backend\requirements.txt
Set-Location backend
.\.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

在另一个终端进入 `frontend` 后启动 Vite。

```powershell
npm ci
npm run dev
```

打开 [本地首页](http://localhost:5173/)。后端提供 [OpenAPI 文档](http://localhost:8000/docs) 和 [健康检查](http://localhost:8000/api/health)。Vite 会把 `/api` 请求转发到本地 8000 端口。

默认业务库为 `backend/data/app.db`。首次启动会建表，推荐路线随代码提供。需要采集景点目录时，配置高德 Web 服务密钥，再在 `backend` 运行 `python scripts/fetch_pois.py --all`。开发时可以在项目根目录的 `.env` 按需设置以下变量。

| 变量 | 用途 |
|---|---|
| `ZHIPU_API_KEY`、`GLM_MODEL` | 智谱模型和相关 AI 能力 |
| `AMAP_API_KEY` | 地点采集、路线与其他高德 Web 服务 |
| `AMAP_JS_KEY`、`AMAP_JS_SECURITY_CODE` | 浏览器动态地图 |
| `QWEATHER_API_KEY`、`QWEATHER_API_HOST` | 选配的和风天气 |
| `JWT_SECRET` | 登录令牌签名，生产环境配置独立密钥 |

切换本地测试或生产数据目录可用进程变量 `TRAVEL_DATA_DIR`。选择外部配置时用 `TRAVEL_ENV_FILE` 指向已存在的绝对文件路径。管理员可在本地注册后，从 `backend` 运行 `python tools/make_admin.py 用户名` 并重新登录。

## 代码入口

| 路径 | 职责 |
|---|---|
| `frontend/src/views/PlannerView.vue` | 首页和行程编辑流程 |
| `frontend/src/store/` | 登录态、游客行程和页面读写状态 |
| `backend/app/routers/trips.py`、`backend/app/db/` | 账号旅行 API、SQLAlchemy 模型和 SQLite 迁移 |
| `backend/app/routers/planner.py`、`backend/app/services/graph.py` | 兼容 AI 规划任务、LangGraph 编排和引用组装 |
| `frontend/e2e/`、`backend/tests/` | 浏览器验收和后端回归 |
| `deploy/` | Nginx、systemd、发布和回退工具说明 |

## 测试

后端离线回归与 GitHub Actions 使用相同筛选条件，在 `backend` 运行。

```powershell
python -m pytest tests -q --ignore=tests/test_m1.py --ignore=tests/test_m2.py -k "not test_plan_stream_saves_history_when_logged_in and not test_graph_compiled_and_flows"
python -X utf8 scripts/eval_plan_output.py
```

精确筛选会保留离线的图结构测试。pytest 使用临时数据库，默认 AI 回放使用合成模型回复。完整的后端测试集包含少量需要真实模型的用例。检索和生成各自的评测方法见 [RAG 与行程生成评测](./docs/RAG.md)。

在 `frontend` 运行前端单测、当前首页与账号页的浏览器回归，以及发布构建。

```powershell
npm ci
node --test test/*.test.js
npx playwright install chromium
$env:TRAVEL_E2E_CHANNEL = "chromium"
npm run test:e2e:two-page
npm run build:travel
```

本地 E2E 会启动独立的后端进程并使用临时 SQLite。需要指定解释器时给 `TRAVEL_E2E_PYTHON` 设置可执行文件路径。GitHub Actions 在 PR 和 main 推送时执行离线 pytest、前端单测、`/travel/` 构建和双页 Playwright。Playwright 的结果产物按提交及运行尝试编号保存。

### 行程首页性能基准

在安装后端依赖的 Python 环境中，从仓库根目录运行 `python backend/scripts/benchmark_trip_list.py --requests 80`。脚本创建临时 SQLite 合成数据，使用同一个账号和 4 并发比较旧列表与新首页，输出完整响应字节数、P50、P95、错误数与 `EXPLAIN QUERY PLAN`。

| 本地 Windows 合成样本 | 返回行程 | 响应字节 | P50 | P95 | 错误 |
|---|---:|---:|---:|---:|---:|
| 旧全量列表 | 100 条详情 | 3,180,470 B | 505.52 ms | 635.55 ms | 0/80 |
| 新首页首屏 | 12 条摘要 | 3,334 B | 6.73 ms | 7.44 ms | 0/80 |

账号有 100 条合成行程，每条含 6 天、每天 5 个安排，另有 2 个待安排地点。新首页和下一页都使用 `ix_trips_user_updated_id`，无需 SQLite 临时排序。前后响应范围见上表，延迟来自同进程 ASGI 测量，无网络或代理耗时。

## 发布与回退

生产从 `/travel/` 提供静态页面，Nginx 代理 `/travel/api/`，后端由 systemd 管理。发布构建用 `npm run build:travel`，再用 `backend/tools/frontend_release.py` 准备并校验产物。后端版本和运行环境按已核对的候选路径切换，外置配置和业务数据目录持续使用。

按 [部署说明](./deploy/README.md#发布与回退入口) 核对有效 systemd 配置、健康状态和产物编号。回退前保留当前业务数据，静态端用本次发布编号回退入口与清单，后端按原机回执恢复此前的代码和服务配置。HTTPS 接入和演练记录见 [切换手册](./deploy/RELEASE_RUNBOOK.md) 及 [历史上线验收](./docs/verification/travel-recovery-cutover-2026-11-26.md)。
