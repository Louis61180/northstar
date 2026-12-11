<div align="center">

# NORTHSTAR — Find Your Direction.

**Personal AI Knowledge Companion**  
面向个人学习的 AI 知识主理人平台

</div>

---

## 1. 项目抬头与核心定位

**Northstar** 是一款面向个人学习的 AI 知识主理人平台，致力于帮助学习者在 **AI、芯片/科技股财报、宏观经济、互联网商业** 四大领域系统性地从零建立认知框架。

### 三大设计理念

| 理念 | 英文锚点 | 核心含义 |
|------|----------|----------|
| **方向感** | Direction | 在信息洪流中帮你找到值得深读的内容，而非制造更多噪音 |
| **长期主义** | Long-term Growth | 服务持续数月乃至数年的知识积累，而非一次性的信息消费 |
| **独立思考** | Independent Thinking | 严格区分事实与观点，鼓励你形成自己的判断，而非被标题党牵着走 |

### 核心特性

- 🎯 **四大领域按需采集**：覆盖 AI 新模型与工具动态、芯片与科技股财报、宏观经济利率与汇率、互联网大厂商业分析；支持每晚定时触发或随时按需手动触发，单次阅读篇数由你自主选择。
- 🛡️ **反标题党与事实/观点分离**：每篇简报严格分离【客观事实】与【各方观点】两个板块，每条引用 100% 附带可点击的 Origin URL（来源不确定时标注 `⚠️ 待确认`）。
- 📐 **极简 / 完整双篇幅模式**：不设一刀切的机械字数上限——`concise`（极简模式）用于碎片时间 1 分钟速览核心结论，`comprehensive`（完整模式）保留完整主旨脉络、数据上下文与推导逻辑链。
- 📶 **L1 / L2 分阶认知推送**：`L1 基础科普版` 自动补充前置背景常识跨过专业门槛；`L2 进阶精简版` 省去基础铺垫，直奔核心数据与深层博弈分析，支持按领域独立设置档位。
- 💡 **查名词 + 考知识点双互动**：阅读时可点击核心术语秒查白话解释与本文语境含义，也可触发「考考我」微测验检验理解深度并将答题记录持久化存入本地学习记录。

---

## 2. 技术栈与模块化单体架构

### 技术栈（Tech Stack）

| 层次 | 技术选型 | 版本 / 说明 | 对应阶段 |
|------|----------|------------|----------|
| 后端语言 | Python | 3.11+（本机已验证 `3.11.7`） | M1~M4 |
| Web 框架 | FastAPI | 模块化单体后端 API | M1 |
| 前端框架 | Next.js + TypeScript | 手机优先响应式 Web App（Node.js 20+） | M5 |
| 数据库 | SQLite → PostgreSQL | 本地开发 SQLite 3.43+ → 生产环境 PostgreSQL | M2 / M6 |
| 信息采集 | `feedparser` · `httpx` · `BeautifulSoup` | RSS 订阅解析 + 网页抓取与清洗 | M2 |
| 任务调度 | `APScheduler` | 定时采集流水线调度 | M2 |
| 容器化 | Docker · Docker Compose | 生产环境容器化部署 | M6 |
| 自动化测试 | `pytest` | 单元测试与集成测试 | M1~M6 |

### 仓库目录结构

```text
Northstar/
├── backend/                        # Python 后端（模块化单体）
│   └── app/
│       ├── core/                   #   核心配置、数据库连接、安全与清洗工具
│       ├── collector/              #   M2 — 信息采集、RSS 解析、URL/指纹去重、降级容错
│       ├── briefing/               #   M3 — AI 简报生成、事实/观点分离、双篇幅与分阶输出
│       └── qa/                     #   M4 — 术语查询、微测验生成与学习记录持久化
├── frontend/                       # M5 — Next.js + TypeScript 极简杂志风前端
├── tests/                          # pytest 自动化测试套件
├── data/                           # 本地 SQLite 数据库文件（已加入 .gitignore）
├── docs/                           # 项目文档
│   ├── requirements.md             #   产品需求文档（PRD v1.0）
│   └── env-check-report.md         #   开发环境检查报告 v1.0
├── assets/                         # 品牌视觉素材与素材收集箱
│   ├── brand/                      #   Logo 与 Hero 视觉资产
│   └── inbox/                      #   待整理素材箱
├── tools/                          # 独立工具目录
│   └── visual-inspiration/         #   DSH 视觉灵感工具（拥有独立 .venv 与 README）
├── .env.example                    # 环境变量模板（安全占位符，零真实密钥）
├── .gitignore                      # Git 忽略规则（.env / .venv / 数据库 / 缓存）
├── Northstar-视觉规则.md            # M5 前端视觉设计规范（开发前必读）
├── Northstar-台账.md                # 项目管理与任务追踪台账
└── README.md                       # 项目说明与新电脑环境重建指南（本文件）
```

---

## 3. 新电脑从零重建环境指南（M0 核心验收项）

> 本节确保任何一台新电脑都能按以下步骤完整复现 Northstar 开发环境。  
> 本机基准工具链版本契约详见 [docs/env-check-report.md](docs/env-check-report.md)。

### 前置依赖

- **Git**：2.40+（`git --version`）
- **Python**：3.11.x（`py -3.11 --version` 或 `python --version`）
- **Node.js & npm**：Node.js 20+ / npm 9+（M5 前端阶段使用）

### 分步操作（Windows PowerShell）

```powershell
# ① 从 GitHub 克隆仓库并进入项目根目录
git clone https://github.com/Louis61180/northstar.git
cd northstar

# ② 显式使用 Python 3.11 创建独立虚拟环境（防止多版本 Python 干扰）
py -3.11 -m venv .venv
# 若系统未安装 py 启动器且默认 python 即为 3.11，可使用：
# python -m venv .venv

# ③ 激活虚拟环境（如遇 PowerShell 执行策略限制，可先执行 Set-ExecutionPolicy -Scope CurrentUser RemoteSigned）
.\.venv\Scripts\Activate.ps1

# ④ 验证虚拟环境绑定是否生效
python --version    # 预期输出：Python 3.11.x
where.exe python    # 第一行应指向当前目录下的 .venv\Scripts\python.exe

# ⑤ 复制环境变量模板生成本地配置文件
Copy-Item .env.example .env
# 请使用编辑器打开 .env，将 LLM_API_KEY 等字段替换为真实值
# 🔴 严禁将 .env 提交到 Git 仓库！

# ⑥ 安装后端依赖并启动 FastAPI（M1-01 起可用）
pip install -r backend/requirements.txt
uvicorn backend.app.main:app --reload --host 127.0.0.1 --port 8000

# ⑦ 安装前端依赖并启动 Mobile-First 骨架（M1-02 起可用，默认请求 http://127.0.0.1:8000/health，可通过 NEXT_PUBLIC_API_BASE_URL 覆盖）
cd frontend; npm install; npm run dev; cd ..

# ⑧ 运行自动化测试（M1 阶段起执行）
python -m pytest tests/ -v
```

> **提示**：退出虚拟环境可执行 `deactivate`。本地所有第三方包仅安装在 `.venv/` 中，不会污染系统全局 Python 环境。

---

## 4. 安全与合规红线

1. **`.env` 密钥隔离**：所有 `LLM_API_KEY`、Token 与数据库密码**仅存放于本地 `.env` 文件**，该文件已被 `.gitignore` 严格忽略；代码仓库仅提交 `.env.example` 安全占位模板。
2. **GitHub Secret Scanning**：推送至 GitHub 仓库后，开启 GitHub Secret Scanning 与 Push Protection，作为防止密钥意外提交的最后一道防线。
3. **版权合规原则**：本地知识库**仅存储文章元数据 + 原文链接（Origin URL）+ AI 生成摘要**，不复制、不持久化存储受版权保护的原文全文；采集模块严格遵守目标站点的 `robots.txt` 协议，绝不绕过付费墙（Paywall）。
4. **Prompt Injection 防护**：AI 简报生成与交互管线必须对外部采集文本与用户输入执行隔离与清洗，防止恶意 Prompt Injection 篡改摘要输出行为或泄露系统提示词。

---

## 5. 路线图（Roadmap M0~M6）与文档索引

### 项目里程碑路线图

| 阶段 | 核心交付内容 | 状态 |
|------|-------------|------|
| **M0** | 环境体检报告、PRD v1.0、模块化单体骨架、`.gitignore` / `.env.example`、根目录 `README.md` | ✅ 已完成 |
| **M1** | FastAPI 后端骨架（`/health` + CORS）、Mobile-First 前端骨架联通、SQLite Schema 与基础测试 | 🚧 进行中（M1-01 / M1-02 已完成） |
| **M2** | 四大领域 RSS/开放源采集、URL + SimHash 去重、单源失败优雅降级、APScheduler 调度 | 🔲 待开始 |
| **M3** | AI 简报生成引擎、客观事实/各方观点分离、100% Origin URL 追溯、极简/完整双篇幅 | 🔲 待开始 |
| **M4** | L1/L2 分阶认知推送、点选查名词接口、考知识点微测验与学习记录持久化 | 🔲 待开始 |
| **M5** | Next.js + TypeScript 极简杂志风前端、桌面/移动端响应式阅读体验 | 🔲 待开始 |
| **M6** | Docker 容器化打包、PostgreSQL 迁移支持、生产环境安全加固与部署 | 🔲 待开始 |

### 文档索引

| 文档 | 链接 | 说明 |
|------|------|------|
| 产品需求文档（PRD v1.0） | [docs/requirements.md](docs/requirements.md) | 产品理念、5 个用户故事（US-01~05）、18 条验收标准与 Non-Goals |
| 开发环境检查报告 v1.0 | [docs/env-check-report.md](docs/env-check-report.md) | 本机工具链版本契约、多版本 Python 说明与目录规划 |
| 视觉设计规范 | [Northstar-视觉规则.md](Northstar-视觉规则.md) | M5 前端实现前必读的极简杂志风视觉规范 |
| 三 Bot 真机运行截图 | [docs/screenshots/README.md](docs/screenshots/README.md) | 三 Bot 辅助线（code / finance / aesthetic）真机截图：图+评论同条、事实/观点分离、分段同步 |

---

## 6. 许可证与作者信息

- **Author**：Louis (`Louis61180`)
- **Project Status**：M0 Completed
- **License**：MIT License（见 [LICENSE](LICENSE)）

---

<div align="center">

*NORTHSTAR — Find Your Direction.*

</div>
