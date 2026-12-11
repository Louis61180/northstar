# Northstar 云端部署说明（阿里云 ECS · Ubuntu 22.04）

本部署方案面向 **1.7G 内存轻量云主机**，与同机运行在 `8791` 端口的既有服务共存。

## 1. 端口与进程分工

| 组件 | 监听地址 | 说明 |
|---|---|---|
| 既有服务 | `*:8791` | 保持不动，严禁冲突 |
| `northstar-api` | `127.0.0.1:8792` | FastAPI + Uvicorn（单 worker，仅本机回环监听） |
| Nginx | `*:80`（按需升级 443） | 反向代理 `/api/` 与 `/health` 至 `127.0.0.1:8792`，并托管静态前端目录 |
| QQ Bot 适配器 | 同机调用 `127.0.0.1:8792` | 通过 `integrations/qqbot_capture.py` 直连本机写入接口 |

> ⚠️ **重要内存约束（严禁踩坑）**：**绝对不要在 1.7G 内存云机上直接运行 `npm run build` / `next build`**，极易触发 OOM 导致同机服务掉线。前端请在开发机完成静态构建后，将产物同步上传至服务器 `/opt/northstar/frontend/out` 目录。

## 2. 环境变量（`/opt/northstar/.env`）

复制 `.env.example` 为 `.env` 并按需配置：

- `APP_ENV=production`
- `NORTHSTAR_DB_PATH=/opt/northstar/data/northstar.db`（可选，默认写到项目 `data/northstar.db`）
- `DEEPSEEK_API_KEY=...`（可选；未设置时自动优雅降级为本地摘要与标签提炼）
- `NORTHSTAR_API_TOKEN=<高强度随机字符串>`（强烈建议云端开启；开启后 `POST /api/items` 强制校验 `Authorization: Bearer <token>`，`GET /health` 与 `GET /api/items` 保持公开可读；留空则保持免鉴权以兼容本地开发）
- `NORTHSTAR_API_URL=http://127.0.0.1:8792/api/items`（供同机 QQ Bot 适配器读取）

生成随机 Token 示例：

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(32))"
```

## 3. 后端服务部署（systemd）

```bash
# 1. 创建虚拟环境并安装依赖（Python 3.11）
cd /opt/northstar
python3.11 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt

# 2. 安装并启动 systemd 服务
sudo cp deploy/northstar-api.service /etc/systemd/system/northstar-api.service
# 按需编辑 WorkingDirectory / User / EnvironmentFile
sudo systemctl daemon-reload
sudo systemctl enable --now northstar-api
sudo systemctl status northstar-api
```

日志与健康检查：

```bash
journalctl -u northstar-api -n 50 --no-pager
curl -s http://127.0.0.1:8792/health
```

## 4. 前端本地静态构建与上传

前端已配置 Next.js 静态导出（`output: "export"`、`images: { unoptimized: true }`），构建产物输出至 `frontend/out/`，可直接由 Nginx 静态托管，**无需在云机运行 Node/Next 进程**。

- **生产静态构建（默认同源相对路径）**：未配置 `NEXT_PUBLIC_API_BASE_URL` 时，浏览器端自动请求 `/health` 与 `/api/items`（由 Nginx 同源反代至 `127.0.0.1:8792`）。构建前请确认 `frontend/.env.local` 中未硬编码本地端口（或临时移除该变量后再构建）。
- **本地开发切换**：在本地执行 `npm run dev` 时，可在 `frontend/.env.local`（已被 `.gitignore` 忽略）中写入：

```env
NEXT_PUBLIC_API_BASE_URL=http://127.0.0.1:8000
```

在**本地开发机**构建并上传静态产物到服务器：

```bash
# 1. 本地构建纯静态目录 frontend/out/
cd frontend
npm ci
npm run build

# 2. 上传产物至云机（任选其一，请替换为实际账号与服务器 IP/域名）
# 方式 A（推荐，macOS/Linux/WSL）：rsync 增量同步并清理旧文件
rsync -avz --delete out/ <user>@<server>:/opt/northstar/frontend/out/

# 方式 B（Windows PowerShell / 无 rsync）：先清空远端旧目录再 scp 上传
ssh <user>@<server> "mkdir -p /opt/northstar/frontend/out && rm -rf /opt/northstar/frontend/out/*"
scp -r out/* <user>@<server>:/opt/northstar/frontend/out/
```

## 5. Nginx 反向代理部署

```bash
sudo cp deploy/nginx-northstar.conf /etc/nginx/sites-available/northstar.conf
# 将 server_name 与 root 路径改为实际域名与静态产物路径
sudo ln -sf /etc/nginx/sites-available/northstar.conf /etc/nginx/sites-enabled/northstar.conf
sudo nginx -t && sudo systemctl reload nginx
```

## 6. 部署后一键连通性核验

在云机项目根目录执行 `deploy/smoke_check.sh`，依次检查 `127.0.0.1:8792/health`、`GET /api/items` 以及带 Bearer Token 的 `POST /api/items`：

```bash
cd /opt/northstar
# 开启写鉴权时（推荐，读取 .env 中的 NORTHSTAR_API_TOKEN 或显式传入）
NORTHSTAR_API_TOKEN="your_token" bash deploy/smoke_check.sh

# 如需通过公网域名/Nginx 核验，可覆盖 BASE_URL
NORTHSTAR_SMOKE_BASE_URL="https://northstar.example.com" NORTHSTAR_API_TOKEN="your_token" bash deploy/smoke_check.sh
```

## 7. QQ Bot 快捷录入集成

同机 QQ Bot 可直接导入 Python 函数或调用 CLI（仅依赖 Python 标准库）：

```python
from integrations.qqbot_capture import handle_qq_message

reply = handle_qq_message("#记 标题\n正文内容")
# 返回 None 表示非 #记 指令；返回字符串则直接回复给用户
```

CLI 调用示例：

```bash
NORTHSTAR_API_TOKEN="your_token" python3 integrations/qqbot_capture.py "#记 阿里云 8792 端口部署验收通过"
```
