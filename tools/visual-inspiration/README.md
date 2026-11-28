# Northstar 视觉灵感 · NS-VIS-01（独立辅助工具）

> **定位**：这是个人日常审美训练的小工具，**不是** Northstar M1~M6 正式产品功能。
> 代码独立放在 `tools/visual-inspiration/`，不接入主产品架构。
> 口号：`NORTHSTAR — Find Your Direction.`

## 一、本机检查结论（2026-11-27 实测）

| 项目 | 结论 |
|---|---|
| DSH | 0.2.2-rc.5，正在运行 |
| dsh-qqbot | 0.43.2 已安装，但它是 DSH 内的 **QQ 风格角色扮演界面**，不连接真实 QQ |
| dsh-bridge | **未安装**（没有 `@wenbin_wb/dsh-bridge` 包、没有配置、没有 AppID/AppSecret） |
| 真实 QQ 通道 | 0 配置：没有官方机器人 AppID/AppSecret |
| Python / Node / Git | 3.11.7 / 24.22.1（DSH 内置 24.21.0）/ 2.56.0 |
| Northstar 主产品代码 | 尚未开始（M0 未开始），所以本工具完全独立 |

结论：**最简可行方案**是用官方 Python SDK `qq-botpy-v2` 直接连 QQ 官方 WebSocket，不装 DSH 插件、不需要公网回调、不需要隧道、不模拟登录个人 QQ。只缺你本人在 q.qq.com 建机器人后填 AppID/AppSecret。

## 二、功能

- 手机 QQ 私聊机器人，发送 **`开启今日视觉灵感`** 触发；不做定时推送。
- 五幕剧策展顺序：
  1. `[01/05]` 空间与光影（自然风景 / 摄影）
  2. `[02/05]` 几何与材质（建筑 / 工业设计）
  3. `[03/05]` 排版与信息（平面 / 信息可视化）
  4. `[04/05]` 经典与时间（The Met 艺术作品）
  5. `[05/05]` 宏大与未知（NASA 科学视觉）
- 每张图附：标题、作者/机构、来源、Origin 链接、许可、视觉焦点、构图与光影、色彩逻辑 + 4~5 个 Hex 色板。
- 5 张发完后追加 `── NORTHSTAR CURATOR ──` 策展提问。
- 支持追问：
  - 回复 `[1~5]`：深度拆解该图；
  - 回复 `[借鉴 1~5]`：如何迁移到 Northstar 首页/卡片；
  - 回复 `[收藏 1~5]`：写入本地 `data/favorites.json`（只入灵感库，**不改** `Northstar-视觉规则.md`）；
  - 也支持「第二张为什么好看」「这组配色有什么共同点」这类自然语言。

## 三、图片来源与合规

| 来源 | 接入方式 | 是否需要 Key | 备注 |
|---|---|---|---|
| The Met | 官方 Collection API `v1.1/search` + `v1/objects` | 否 | 只取 `isPublicDomain=true` 的 CC0 作品；v1 search 已于 2026-10-01 退役 |
| NASA | 官方 `images-api.nasa.gov` | 否 | 使用 NASA Media Usage Guidelines |
| Unsplash | 官方 `api.unsplash.com` | 是（`UNSPLASH_ACCESS_KEY`） | 遵守 API 要求：热链、署名、下载触发；未填 key 自动跳过 |
| Trove Pictures | **无公开 API**，条款禁止自动化抓取 | — | 不抓取；保留为手动链接位 |

不会编造作者、机构或链接；取不到就减少数量并如实提示。

## 四、QQ 官方限制与发送策略

官方文档：**单聊每条入站消息最多 4 条被动回复**，且 `msg_type=7` 富媒体消息**不能同时带文字**。

因此手机端优先用 QQ 原生图片消息，按批发送：

1. 触发后：1 条文字（主题 + 说明）+ 前 3 张原生图片 = 4 条回复；
2. 用户回复「继续」：剩余 2 张图片 + 2 条分析文字 = 4 条回复；
3. 图片在手机 QQ 中直接显示，不依赖 Markdown 渲染。

`QQ_SEND_MODE=markdown` 是可选实验模式（一条 Markdown 图文），默认 `media`，以保证手机可见。

## 五、安装与启动

### 1. 创建 QQ 官方机器人（只有你能做）

1. 打开 <https://q.qq.com>，创建一个机器人；
2. 申请「单聊」/私聊消息能力；
3. 在沙箱环境把测试 QQ 号加入白名单（未发布前只能沙箱使用）；
4. 用测试 QQ 号添加机器人为好友；
5. 复制机器人的 **AppID / AppSecret**。

### 2. 填写本机配置

打开 `tools/visual-inspiration/.env`，填：

```ini
QQ_APPID=你的AppID
QQ_APPSECRET=你的AppSecret
QQ_SANDBOX=true
```

`.env` 已被 `.gitignore` 忽略；不要提交，不要发到聊天里。首次联调可先留空 `QQ_OWNER_OPENID`，从日志看到脱敏 openid 后再收紧。

### 3. 启动

双击 `start_qq_bot.bat`，或在终端：

```bat
cd /d "D:\Louis的个人学习记录\项目\Northstar\tools\visual-inspiration"
.venv\Scripts\python.exe -m northstar.cli bot
```

然后在手机 QQ 私聊机器人，发送：**开启今日视觉灵感**。

### 4. 不接 QQ 先看效果

双击 `start_demo.bat`，会在本机抓 5 张图并打印完整卡片文本，同时保存到 `data/demo-日期.md`。

## 六、常用命令

```bat
.venv\Scripts\python.exe -m northstar.cli check
.venv\Scripts\python.exe -m northstar.cli demo --count 5
.venv\Scripts\python.exe -m northstar.cli followup "第二张为什么好看"
.venv\Scripts\python.exe -m northstar.cli bot
```

## 七、文件与数据

- `northstar/sources.py`：Met / NASA / Unsplash 官方接口；Trove 只保留手动位；
- `northstar/pipeline.py`：五幕剧编排、下载、去重、分析、会话；
- `northstar/features.py`：像素级构图/色彩/光影/留白特征；
- `northstar/analyzer.py`：确定性审美文本 + 可选本地 Ollama 视觉模型；
- `northstar/qq_bot.py`：QQ 官方 WebSocket、4 条回复预算、图片分批；
- `northstar/qq_format.py`：克制文本模板与策展人收尾；
- `northstar/followup.py`：`[1~5]` / `[借鉴 1~5]` / `[收藏 1~5]` 与自然语言；
- `data/state.json`：去重、会话、分析缓存（单文件 JSON，无数据库）；
- `data/favorites.json`：视觉灵感收藏（只入灵感库，不改正式规范）。

## 八、手机验收清单

- [ ] 手机 QQ 能搜到机器人并加好友；
- [ ] 私聊发送「开启今日视觉灵感」有回复；
- [ ] 手机 QQ 里能看到 3 张原生图片（不是链接卡片）；
- [ ] 回复「继续」能看到剩余 2 张 + 分析文字；
- [ ] 每张图有标题、作者/机构、Origin、许可、Hex 色板；
- [ ] 回复 `3` / `借鉴 2` / `收藏 1` 有正确响应；
- [ ] 收藏写入 `data/favorites.json`，`Northstar-视觉规则.md` 未被修改；
- [ ] 没有创建任何定时任务；只有主动触发才发送。

## 九、当前状态与限制（如实）

- 代码、真实抓取 demo、6 个测试已通过；**真实手机 QQ 尚未联调**，因为本机没有 QQ 官方机器人凭据。
- 当前审美分析是**像素特征驱动的确定性分析**，不是大模型看图；本机 Ollama 只有文本模型，视觉模型 `qwen2.5vl:3b` 因网络未下载成功。`VISION_PROVIDER=auto` 会在模型可用时自动切换。
- Unsplash 在未填 Access Key 前自动跳过；Trove 因无公开 API 且条款禁止自动化，不抓取。
- 不创建每日定时任务；不开放公网端口；不使用非官方协议登录个人 QQ。
