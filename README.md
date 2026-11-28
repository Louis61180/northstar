<div align="center">

# NORTHSTAR

### Find Your Direction.

**Personal AI Knowledge Companion**
面向个人学习的 AI 知识主理人平台

</div>

---

## 设计理念

| 理念 | 锚点 | 一句话 |
|------|------|--------|
| **方向感** | Direction | 在信息洪流中帮你找到值得深读的内容，而非制造更多噪音 |
| **长期主义** | Long-term Growth | 服务持续数月乃至数年的知识积累，而非一次性的信息消费 |
| **独立思考** | Independent Thinking | 严格区分事实与观点，鼓励你形成自己的判断 |

### 核心特性

- 🎯 **四大领域按需采集** — AI 动态 · 芯片/科技股财报 · 宏观经济 · 互联网商业，单次阅读篇数由你自主选择
- 🛡️ **反标题党 · 事实/观点分离** — 每条引用 100% 附带原文链接，严格区分客观事实与各方观点
- 📐 **极简 / 完整双篇幅** — `concise` 模式 1 分钟速览核心结论，`comprehensive` 模式保留完整推导逻辑链
- 📶 **L1 / L2 分阶认知推送** — `L1 基础科普版` 铺垫前置常识跨过门槛，`L2 进阶精简版` 直奔深层分析
- 💡 **查名词 + 考知识点双互动** — 点击术语秒查白话解释，触发"考考我"检验理解深度并存入学习记录

---

## 技术栈与架构

### Tech Stack

| 层 | 技术 | 版本 / 说明 | 阶段 |
|----|------|------------|------|
| 后端语言 | Python | 3.11+ | M1~M4 |
| Web 框架 | FastAPI | — | M1 |
| 数据库 | SQLite → PostgreSQL | SQLite 3.43+（开发）→ PostgreSQL（生产） | M2 |
| 信息采集 | feedparser · httpx · BeautifulSoup | RSS + 网页解析 | M2 |
| 任务调度 | APScheduler | 定时采集 | M2 |
| 前端框架 | Next.js + TypeScript | Node.js 20+ | M5 |
| 容器化 | Docker · Docker Compose | 生产部署 | M6 |
| 测试 | pytest | — | M1~ |

### Directory Tree

```
Northstar/
├── backend/                        # Python 后端（模块化单体）
│   └── app/
│       ├── core/                   #   核心配置、数据库连接、安全工具
│       ├── collector/              #   M2 — 信息采集、RSS 解析、去重
│       ├── briefing/               #   M3 — AI 简报生成、来源追溯
│       └── qa/                     #   M4 — 术语查询、微测验、学习记录
├── frontend/                       # M5 — Next.js + TypeScript 手机优先 Web App
├── tests/                          # pytest 自动化测试
├── data/                           # 本地 SQLite 数据库文件（已 .gitignore）
├── docs/                           # 项目文档
│   ├── requirements.md             #   产品需求文档（PRD v1.0）
│   └── env-check-report.md         #   开发环境检查报告 v1.0
├── tools/                          # 独立工具
│   └── visual-inspiration/         #   DSH 视觉灵感工具（独立 .venv）
├── .env.example                    # 环境变量模板（安全占位，无真实密钥）
├── .gitignore                      # Git 忽略规则（密钥 · 数据库 · 缓存）
├── Northstar-视觉规则.md            # 前端视觉设计规范（M5 必读）
├── Northstar-台账.md                # 项目管理台账
└── README.md                       # 本文件
```

---

## 从零开始：新电脑环境重建指南

> 本节是 M0 的核心验收项：确保任何一台新电脑都能按以下步骤完整复现开发环境。
> 详细版本号契约参见 [docs/env-check-report.md](docs/env-check-report.md)。

### 前置要求

| 工具 | 最低版本 | 检查命令 |
|------|---------|---------|
| Git | 2.40+ | `git --version` |
| Python | 3.11.x | `python --version` |
| Node.js | 20+ | `node -v` |
| npm | 9+ | `npm -v` |

### 分步操作（Windows PowerShell）

```powershell
# ① 克隆仓库
git clone https://github.com/Louis61180/northstar.git
cd northstar

# ② 创建 Python 虚拟环境（显式指定 Python 3.11，防多版本干扰）
#    Windows 推荐用 py 启动器显式指定 3.11；若无 py 启动器且默认 python 为 3.11，可直接用 python
py -3.11 -m venv .venv
# 或：python -m venv .venv

# ③ 激活虚拟环境
.\.venv\Scripts\Activate.ps1

# ④ 确认虚拟环境中的 Python 版本
python --version    # 应显示 Python 3.11.x
where.exe python    # 第一行应指向 .venv\Scripts\python.exe

# ⑤ 安装后端依赖（M1 阶段创建 requirements.txt 后执行）
# pip install -r backend/requirements.txt

# ⑥ 复制环境变量模板并填入真实密钥
Copy-Item .env.example .env
# 用编辑器打开 .env，将 LLM_API_KEY 等替换为真实值
# 🔴 严禁将 .env 提交到 Git！

# ⑦ 前端依赖安装（M5 阶段执行）
# cd frontend && npm install

# ⑧ 运行测试（M1 阶段执行）
# python -m pytest tests/ -v
```

> **虚拟环境原理**：激活 `.venv` 会将 `.venv\Scripts\` 插到 PATH 最前面，让这个目录里的 `python` 和 `pip` "遮蔽"系统全局的版本，实现项目间依赖完全隔离。退出虚拟环境执行 `deactivate`。

---

## 安全与合规红线

### 密钥隔离

- 所有 API Key、Token、密码**只存在于 `.env` 文件**中，该文件已被 `.gitignore` 忽略。
- 仓库中仅提交 `.env.example`（变量名 + 安全占位说明，零真实密钥）。
- 推送至 GitHub 后，建议开启 **Secret Scanning** 防止密钥意外泄露。

### 版权合规

- 本地知识库**仅存储元数据 + 原文链接 + AI 生成的摘要**，不复制存储原文全文。
- 信息采集严格遵守目标站点的 `robots.txt` 规则，不绕过付费墙。

### Prompt Injection 防护

- AI 简报生成管线须对用户输入与采集内容做清洗，防止恶意 Prompt 注入改变摘要行为或泄露系统提示词。

---

## 路线图

| 阶段 | 里程碑 | 状态 |
|------|--------|------|
| **M0** | 环境体检 · PRD · 目录骨架 · README | ✅ 已完成 |
| **M1** | FastAPI 骨架 · 数据库 Schema · CI 基础 | 🔲 待开始 |
| **M2** | RSS 采集 · 去重 · 降级容错 | 🔲 待开始 |
| **M3** | AI 简报生成 · 事实/观点分离 · 双篇幅 | 🔲 待开始 |
| **M4** | 分阶推送 · 术语查询 · 微测验 | 🔲 待开始 |
| **M5** | Next.js 前端 · 极简杂志风 · 响应式 | 🔲 待开始 |
| **M6** | Docker 部署 · 生产加固 | 🔲 待开始 |

### 文档索引

| 文档 | 路径 | 说明 |
|------|------|------|
| 产品需求文档（PRD v1.0） | [docs/requirements.md](docs/requirements.md) | 5 个用户故事 · 18 条验收标准 · 主理人修订痕迹 |
| 环境检查报告 v1.0 | [docs/env-check-report.md](docs/env-check-report.md) | 本机工具链版本号 · 安装路径 · 隔离策略 |
| 视觉设计规范 | [Northstar-视觉规则.md](Northstar-视觉规则.md) | M5 前端实现前必读 |

---

## 许可证与作者

| 项目 | 值 |
|------|-----|
| **Author** | Louis (`Louis61180`) |
| **Project Status** | M0 Completed |
| **License** | *待定（建议 M1 阶段确定，推荐 MIT 或 Apache 2.0）* |

---

<div align="center">

*NORTHSTAR — Find Your Direction.*

</div>
