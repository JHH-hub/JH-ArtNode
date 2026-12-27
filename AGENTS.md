# AGENTS.md · JH-ArtNode AI 协作上下文导航

本文档为 `JH-ArtNode` 仓库的 AI 协作导航与工程规范。参与本仓库开发的 AI Agent（Claude Code、Antigravity、OpenCode、Cursor、GitHub Copilot 等）在阅读、修改或提交代码前，请先阅读本文件。

---

## 1. 项目定位与核心工作流（v2.0）

`JH-ArtNode` 是面向**小游戏美术 AIGC 工作流**的决策节点工具（原版 Python GUI `OneKeyStyleTransfer` 的 Web + 浏览器扩展升级版）。其核心目标是通过结构化提示词工程降低美术生产中的认知负荷，并辅助跨越 Norman 双鸿沟模型中的「执行鸿沟（Gulf of Execution）」。

系统围绕 **5 个核心决策节点** 运作：
1. **节点 1 · 意图梳理与安全区画布 (`/clarify`)**：将策划粗糙剧本与茬点清单拆分为**「底图直出静态元素」**与**「后期局部重绘 / Spine 动态锚点」**，支持在交互式 `9:16 / 16:9` 画布上拖框标注静态（蓝）/ 动态（紫）锚点，实时告警顶底 `12%` UI 遮挡死区越界，并输出严格去除了风格词的 `pure_content_prompt` 供节点 2 无污染导入。
2. **节点 2 · 内容图 6 维解耦解析 (`/analyze`, `role=content`)**：优先使用 Gemini Structured Outputs 提取 `[CONTENT-1 主体]`、`[CONTENT-2 场景]`、`[CONTENT-3 构图]`（含 9:16 安全区与非对称纵深）、`[CONTENT-4 视角]`、`[CONTENT-5 几何与线条]`、`[CONTENT-6 关键细节]`，渲染为可勾选/编辑的维度积木卡片，并内置解耦纯度审查与一键去污染。
3. **节点 3 · 风格图 7 维解耦解析 (`/analyze`, `role=style`)**：提取 `[STYLE-1 媒介]`、`[STYLE-2 调色]`、`[STYLE-3 光影语言]`、`[STYLE-4 笔触与材质]`、`[STYLE-5 画面氛围]`、`[STYLE-6 标志元素]`、`[STYLE-7 一句话风格标签]`，附带 Pillow 真实像素 Top-6 色板条（点击复制 Hex）与黑白灰明度检查（Value Check）。
4. **节点 4 · 多引擎提示词合并编译 (`/merge`)**：支持 `general`（通用结构保留）、`gemini`（Nano Banana / GPT Image）、`flux`（FLUX / Qwen-Image）、`midjourney`（自动追加 `--ar` / `--no`）、`sdxl`（SDXL / Anima + 自动 Negative Prompt）五种编译目标。
5. **节点 5 · 并发反向提词 (`/reverse`)**：服务端通过 `asyncio.gather` 并发执行内容与风格双路解耦，提速 50%，支持一键导入工作流。

---

## 2. 仓库目录与架构索引

```text
JH-ArtNode/
├── .gitignore                # 忽略 .env, .venv/, __pycache__/, .pytest_cache/ 等
├── backend/                  # FastAPI 全异步后端服务
│   ├── main.py               # FastAPI 入口、安全 CORS、异步重试、API 路由与静态资源托管
│   ├── prompts.py            # Structured Prompts、正则兜底、纯度审查/清洗、多引擎编译器
│   ├── schemas.py            # Pydantic v2 Schema（用于 Gemini response_schema）
│   ├── image_utils.py        # 透明底中性灰合成、降采样、色板/明度统计、防 SSRF 下载
│   ├── requirements.txt      # FastAPI, Uvicorn, google-genai>=1.0.0, httpx, pydantic, Pillow
│   ├── .env.example          # 环境变量模板 (GOOGLE_API_KEY, ANALYZE_MODEL, HOST, PORT, ALLOWED_ORIGINS)
│   └── tests/
│       └── test_artnode.py   # 24 项单元测试与 FastAPI Mock 端到端测试
├── frontend/
│   └── public/               # 零构建纯原生前端
│       ├── index.html        # 工作台主结构（含参考图检查器、多引擎栏、全局 Ctrl+V 贴图）
│       ├── styles.css        # 深色美术工作台样式
│       ├── canvas_tools.js   # SafeZoneCanvas (9:16 框选画布) + 色板/明度条渲染器
│       └── app.js            # 前端状态机、双语零消耗秒切、维度积木、X-Gemini-Key 透传
├── extension/                # Chrome / Edge 浏览器插件 (Manifest V3)
│   ├── manifest.json         # MV3 扩展配置
│   ├── background.js         # Service Worker：优先扩展侧抓图上传 /analyze，降级 /analyze-url
│   ├── content.js            # Shadow DOM 隔离浮窗（DOM API 防 XSS + 双语切换 + 色板）
│   ├── popup.html            # 扩展弹出面板（健康灯 + Key + 语言 + 色板 + ?cp&sp 跳转传参）
│   ├── gen_icons.py          # 基于 Pillow 的纯代码图标生成脚本
│   └── icons/
├── AGENTS.md
├── CLAUDE.md
└── README.md
```

### 2.1 安全与稳定性机制
- **CORS 限制**：仅放行 `localhost` / `127.0.0.1` 任意端口与 `chrome-extension://`，可通过 `ALLOWED_ORIGINS` 环境变量扩展。
- **SSRF / OOM 防护 (`image_utils.py`)**：`/analyze-url` 仅允许 `http/https`，解析 DNS 后阻断私网/回环/链路本地/保留 IP，限制 3 次安全跳转并流式限制 `<= 10MB`，再经 Pillow 魔数校验。
- **透明 PNG 中性灰合成**：对含 Alpha 通道的游戏立绘/拆件合成在 `#808080` 中性灰底上，避免变成黑底误导 VLM 光影判断；色板与明度计算忽略透明像素。
- **全异步与安全拦截容错**：`client.aio.models.generate_content` 配合 `asyncio.sleep` 对 `429/500/503/UNAVAILABLE/RESOURCE_EXHAUSTED` 退避重试；配置 `BLOCK_ONLY_HIGH` 减少民俗悬疑素材误杀，空文本返回清晰 `422`。

---

## 3. 启动与验证命令

```powershell
# 1. 创建虚拟环境并安装依赖
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt pytest

# 2. 启动后端（默认 http://127.0.0.1:8765）
.\.venv\Scripts\python.exe main.py

# 3. 运行测试套件
.\.venv\Scripts\python.exe -m pytest tests/test_artnode.py -v
```

---

## 4. 编码与维护规范

1. **提示词契约一致性**：
   - 若修改 `MERGE_TEMPLATE_ZH` / `MERGE_TEMPLATE_EN`，需同步检查 `frontend/public/app.js`、`extension/content.js` 与 `extension/popup.html` 中的本地离线合并兜底模板，保持三端一致。
2. **零构建依赖原则**：
   - `frontend/public/` 与 `extension/` 保持原生 HTML/CSS/JS 结构，不引入 npm 打包工具链。
3. **安全与隐私红线（零泄露原则）**：
   - **严禁提交真实密钥**：`backend/.env` 及任何真实的 `GOOGLE_API_KEY`（`AIza...`）绝不可进入 Git 暂存区；仓库仅保留 `backend/.env.example` 占位符。
   - **严禁提交个人隐私信息**：代码、注释、文档与 Commit Message 中不得出现个人真实姓名、私人邮箱、手机号、局域网/公网 IP 或带个人用户名的本机绝对路径。
4. **Git 提交规范**：
   - 遵循 Conventional Commits（`feat:`、`fix:`、`docs:`、`refactor:`、`chore:`）。
   - 提交前务必执行 `git status` 与 `git diff --cached`，确认无 `.env`、`.venv/`、`__pycache__/` 或敏感凭据混入。
