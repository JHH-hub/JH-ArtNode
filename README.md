# ArtNode v2.0 — Web + 浏览器插件版

> 面向小游戏美术 AIGC 工作流的决策节点工具（原版 Python GUI 工具的 Web + 扩展重构升级版）。

## 核心决策节点功能（5 节点流水线）

- **节点 1 — 💬 意图梳理与 9:16 安全区画布 (`/clarify`)**：
  - 将策划模糊剧本与茬点清单拆分为**「底图直出静态元素」**与**「后期局部重绘 / Spine 动态锚点」**。
  - 内置交互式 `9:16 / 16:9` 安全区框选画布，实时校验顶底 `12%` UI 死区越界警告，并输出无风格污染的 `pure_content_prompt` 供节点 2 无损导入。
- **节点 2 — 🖼 内容图 6 维解耦解析 (`/analyze` role=content)**：
  - 基于 Gemini Structured Outputs 提取主体、场景、构图（含 9:16 安全区分布）、视角、几何线条、关键细节（含拆层锚点）。
  - 渲染为**可勾选/可编辑维度积木卡片**，内置**解耦纯度审查器与一键清洗**（检测颜色/风格词污染）。
- **节点 3 — 🎨 风格图 7 维解耦解析 (`/analyze` role=style)**：
  - 提取媒介、调色、光影语言、笔触材质、画面氛围、标志元素、一句话风格标签。
  - 附带 **Pillow 真实像素 Top-6 主色色板条（点击复制 Hex）**与**黑白灰明度检查（Value Check）**，并检测具体物件名词污染。
- **节点 4 — ⚡ 多引擎提示词合并编译 (`/merge`)**：
  - 支持 `general`（通用结构保留）、`gemini`（Nano Banana / GPT Image）、`flux`（FLUX / Qwen-Image）、`midjourney`（自动拼 `--ar`/`--no`）、`sdxl`（SDXL / Anima + 自动 Negative Prompt）五种目标引擎编译。
- **节点 5 — 🔍 并发反向提词 (`/reverse`)**：
  - 跨越执行鸿沟（Gulf of Execution），服务端使用 `asyncio.gather` 并发解耦内容与风格，提速 50%。
- **Web 版 + 加固浏览器插件**：
  - Web 端支持全局 `Ctrl+V` 贴图、全局双语零消耗切换、前端 `X-Gemini-Key` 透传与健康状态指示。
  - 插件端采用 Shadow DOM 隔离防 XSS、扩展侧优先抓图避开防盗链 403、双语与色板同步。

---

## 快速开始

### 1. 后端服务

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
# 编辑 .env，填入你的 GOOGLE_API_KEY（或启动后在网页顶部填入）
python main.py
```

默认服务监听 `http://127.0.0.1:8765`，同时托管前端页面。

### 2. 运行测试

```powershell
pytest backend/tests/test_artnode.py -v
```

### 3. 安装浏览器插件

1. Chrome / Edge 打开 `chrome://extensions/`
2. 开启「开发者模式」
3. 点「加载已解压的扩展程序」，选择 `extension/` 目录

---

## 目录结构

```text
JH-ArtNode/
├── .gitignore
├── backend/
│   ├── main.py               # FastAPI 全异步服务入口与安全中间件
│   ├── prompts.py            # 结构化 System Prompts、纯度审查/清洗、多引擎编译器
│   ├── schemas.py            # Pydantic v2 Structured Outputs Schema
│   ├── image_utils.py        # 透明底灰底合成、色板/明度分析、防 SSRF 安全下载
│   ├── requirements.txt
│   ├── .env.example
│   └── tests/
│       └── test_artnode.py   # 单元测试与 FastAPI Mock 端到端测试
├── frontend/
│   └── public/
│       ├── index.html        # 零构建 Web 工作台骨架
│       ├── styles.css        # 深色美术工作台样式
│       ├── canvas_tools.js   # 9:16 安全区框选画布 + 色板/明度辅助渲染
│       └── app.js            # 前端状态机、双语零耗切换、维度积木与编译控制
└── extension/
    ├── manifest.json
    ├── background.js         # Service Worker（扩展侧抓图 + 队列缓存）
    ├── content.js            # Shadow DOM 隔离浮窗（XSS 防护 + 色板 + 双语切换）
    ├── popup.html            # 扩展弹出面板（健康灯 + Key + 语言 + 跳转传参）
    ├── gen_icons.py
    └── icons/
```

---

## API 接口

| 方法 | 路径 | 说明 |
|------|------|------|
| GET  | `/health` | 健康检查（含版本、模型、Key 状态、支持引擎列表） |
| POST | `/clarify` | 节点 1 意图梳理（支持 `canvas_annotations` 与无污染 `pure_content_prompt` 输出） |
| POST | `/analyze` | 上传图片解耦分析（返回双语 Prompt、结构化维度、纯度审计、像素色板与明度统计） |
| POST | `/analyze-url` | 防 SSRF 图片 URL 下载分析（限 http/https 公网 IP、防 OOM、魔数校验） |
| POST | `/merge` | 多引擎提示词编译（`general` / `gemini` / `flux` / `midjourney` / `sdxl`） |
| POST | `/reverse` | 并发反向提词（`mode=both` 时并发执行内容+风格解耦） |
| POST | `/clean-pollution` | 一键清洗内容/风格提示词中的跨维污染词 |
| POST | `/palette` | 纯本地 Pillow 像素色板与黑白灰明度分析（0 API 消耗） |
