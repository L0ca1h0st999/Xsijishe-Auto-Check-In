# 司机社自动签到 (Xsijishe Auto Check-In)

基于 Python 与 GitHub Actions 的司机社论坛（Discuz! `k_misign` 插件）自动化打卡签到工具。支持单账号与多账号，内置双运行内核（轻量 HTTP / 无头浏览器过盾）、网络连通性诊断、Vercel 反向代理支持、异常隔离、防风控随机休眠与缓存幂等机制。

---

## 功能特性

- **双运行内核设计**：
  - **路线一：轻量 HTTP 模式（默认）**：基于 `requests`，搭配 Vercel 免费反向代理或直连，零冗余开销，数秒内完成打卡。
  - **路线二：无头浏览器过盾模式（可选）**：基于 `Playwright` 自动化内核，自动执行 Cloudflare 5秒盾（Turnstile / JS Challenge）动态质询，彻底解决机房 IP 触发 HTTP 403 拦截问题。
- **双定时调度与失败兜底**：北京时间每天 08:30 执行签到，12:30 自动重试兜底。
- **日期级幂等缓存**：当天账号全部签到成功后自动写入 GitHub Actions Cache，同一天内后续定时或重复触发自动跳过，节省 Actions 运行额度。
- **网络诊断与健康检查**：内置出网 IP、目标 DNS 解析、TCP 延迟与 HTTP 网关响应诊断，便于排查环境问题。
- **多账号与独立隔离**：支持换行或 `&&` 分隔多账号配置，各账号独立执行，单账号异常不影响其他账号。
- **动态令牌自动提取**：自动从新版签到页（`plugin.php?id=k_misign:sign`）提取动态 `formhash` CSRF 令牌，通过 `POST` + JSON 接口完成打卡，并兼容旧版 `k_misign` 页面。
- **异常状态码容错**：兼容站点签到页返回 HTTP `500` 但仍携带完整有效 HTML 正文的情况，避免误报错。
- **丰富的签到统计**：输出用户名、连续签到、签到称号、积分奖励、累计天数、本月签到、今日排名与连签进度提示。
- **防风控随机延迟**：定时执行时自动加入 0~60 秒随机延迟，并附带主流浏览器 Client Hints 请求头。
- **仓库自动保活机制**：每月在独立的 `heartbeat` 分支生成空提交，防止 GitHub 官方因仓库 60 天无活动自动停用定时任务。

---

## 快速开始

### 1. Fork 本仓库并启用 Actions

1. 点击本仓库右上角 **Fork** 按钮。
2. 进入 Fork 后的仓库，切换到 **Actions** 页面。
3. 若提示工作流未启用，点击 **"I understand my workflows, go ahead and enable them"**。

### 2. 获取论坛登录 Cookie

在电脑端浏览器中登录司机社论坛（`https://xsijishe.com`）后获取 Cookie：

1. 打开浏览器登录 [司机社](https://xsijishe.com/)。
2. 按 `F12` 打开开发者工具，切换到 **Network（网络）** 标签页。
3. 刷新页面或访问 [签到页面](https://xsijishe.com/plugin.php?id=k_misign:sign)（旧链接 `k_misign-sign.html` 仍可访问）。
4. 在网络请求列表中点击任意 `xsijishe.com` 请求（如 `plugin.php?id=k_misign:sign`）。
5. 在 **Headers（标头）** -> **Request Headers（请求标头）** 中找到 `Cookie`。
6. 复制整串 `Cookie` 内容。
   - 基础鉴权通常包含 `*_saltkey` 与 `*_auth`（当前站点前缀示例：`dzddd0718a8dac_2132_saltkey`、`dzddd0718a8dac_2132_auth`），如页面触发 Cloudflare 验证还需包含 `cf_clearance`。

### 3. 配置 GitHub Actions Secrets

进入 Fork 仓库，点击 **Settings** -> **Secrets and variables** -> **Actions** -> **New repository secret**：

| Secret / Variable 名称 | 是否必需 | 说明 |
| :--- | :--- | :--- |
| `COOKIE_XSIJISHE` | **必需** | 用户的论坛登录 Cookie |
| `USE_BROWSER` | 可选 | 设为 `true` 开启无头浏览器过盾模式（Playwright），默认 `false` |
| `VERCEL_PROXY_URL` | 可选 | Vercel 反代域名（如 `https://xxx.vercel.app`），HTTP 模式推荐 |
| `USER_AGENT` | 可选 | 自定义浏览器 User-Agent（默认预设现代 Chrome 155 UA） |
| `PROXY` | 可选 | 自定义 HTTP/SOCKS5 代理地址（如 `http://1.2.3.4:7890`） |

#### COOKIE_XSIJISHE 配置格式

- **单账号（直接粘贴完整 Cookie）**：
  ```text
  dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; ...
  ```

- **单账号（自定义昵称）**：
  ```text
  user=老司机张三; cookie=dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; ...
  ```

- **单账号（指定使用浏览器模式）**：
  ```text
  user=老司机张三; mode=browser; cookie=dzddd0718a8dac_2132_saltkey=xxxxxx; ...
  ```

- **多账号（换行或 `&&` 分隔）**：
  ```text
  user=张三; cookie=dzddd0718a8dac_2132_...;
  user=李四; cookie=dzddd0718a8dac_2132_...;
  ```

---

## 运行模式说明

### 路线一：轻量 HTTP 模式（默认）
- **特点**：速度极快（数秒内完成），无需安装额外浏览器组件。
- **解决 403 与同源校验问题**：由于 GitHub Actions 机房 IP 容易被 Cloudflare 拦截，可配合免费的 Vercel 反向代理使用。
  - **重要**：新版 `k_misign` 签到接口校验 `Origin` / `Referer` 必须为 `https://xsijishe.com`。仅使用简单的 `rewrites` 会在浏览器模式下触发 `请求无效或无签到权限，请刷新后重试`，且可能出现 `/` 返回 404；而普通 Serverless Function 反向代理会经由美国 `iad1` 节点二次出网，容易触发 Cloudflare 403。推荐使用 **Vercel Edge `routes` + `transforms`**（保留边缘节点直转并改写请求头）：
    ```json
    {
      "$schema": "https://openapi.vercel.sh/vercel.json",
      "version": 2,
      "routes": [
        {
          "src": "^/plugin\\.php$",
          "dest": "https://xsijishe.com/plugin.php",
          "transforms": [
            {
              "type": "request.headers",
              "op": "set",
              "target": { "key": "origin" },
              "args": "https://xsijishe.com"
            },
            {
              "type": "request.headers",
              "op": "set",
              "target": { "key": "referer" },
              "args": "https://xsijishe.com/plugin.php?id=k_misign:sign"
            }
          ]
        },
        {
          "src": "^/(.*)$",
          "dest": "https://xsijishe.com/$1",
          "transforms": [
            {
              "type": "request.headers",
              "op": "set",
              "target": { "key": "origin" },
              "args": "https://xsijishe.com"
            },
            {
              "type": "request.headers",
              "op": "set",
              "target": { "key": "referer" },
              "args": "https://xsijishe.com/"
            }
          ]
        }
      ]
    }
    ```
  - 同时，脚本在浏览器模式（`USE_BROWSER=true`）走反代域名时会自动将页面 `<base href="https://xsijishe.com/" />` 改写为反代域名，确保 `sign-ui.js` 同源校验通过。
  - 将生成的域名填入 GitHub Secrets 的 `VERCEL_PROXY_URL`。

### 路线二：无头浏览器过盾模式（推荐，遇 403 启用）
- **特点**：通过 Playwright 驱动无头 Chromium，完整执行 Cloudflare 客户端 JavaScript 质询并获取通行凭证后完成签到。
- **启用方式**（满足任意一种即可）：
  1. **全局启用**：在 GitHub Secrets 或 Variables 中添加 `USE_BROWSER=true`。
  2. **手动单次启用**：在 GitHub Actions 页面点击 **Run workflow** 时，勾选 **启用无头浏览器过盾模式 (Playwright)**。
  3. **账号级启用**：在 `COOKIE_XSIJISHE` 对应账号行加入 `mode=browser;`。

---

## 本地运行与开发调试

本项目支持标准 `Python` 以及现代极速包管理器 `uv`。

### 方式一：标准 Python 模式

```bash
# 1. 克隆代码
git clone https://github.com/your-username/Xsijishe-Auto-Check-In.git
cd Xsijishe-Auto-Check-In

# 2. 创建并激活虚拟环境
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

# 3. 安装开发依赖
pip install -r requirements-dev.txt

# 若需要使用无头浏览器模式，额外安装：
pip install playwright
playwright install chromium

# 4. 设置环境变量并执行
# Windows PowerShell
$env:COOKIE_XSIJISHE = "user=我的账号; cookie=dzddd0718a8dac_2132_saltkey=...; dzddd0718a8dac_2132_auth=...;"
python checkIn_Xsijishe.py

# Linux / macOS
export COOKIE_XSIJISHE="user=我的账号; cookie=dzddd0718a8dac_2132_saltkey=...; dzddd0718a8dac_2132_auth=...;"
python checkIn_Xsijishe.py

# 5. 运行单元测试
pytest -v
```

### 方式二：uv 极速模式（推荐）

```bash
# 1. 创建环境并安装依赖
uv venv
uv pip install -r requirements-dev.txt

# 若需要使用无头浏览器模式，额外安装：
uv pip install playwright
uv run playwright install chromium

# 2. 本地执行脚本
# Windows PowerShell
$env:COOKIE_XSIJISHE = "user=我的账号; cookie=dzddd0718a8dac_2132_saltkey=...; dzddd0718a8dac_2132_auth=...;"
uv run checkIn_Xsijishe.py

# 开启无头浏览器模式运行
$env:USE_BROWSER = "true"
uv run checkIn_Xsijishe.py

# 3. 执行测试
uv run pytest -v
```

---

## 签到接口协议说明（2026 改版）

新版司机社 `k_misign` 插件（`Discuz! X3.5`，由 `sign-ui.js` 驱动）已切换为表单 + JSON 协议：

- **签到页地址**：`GET https://xsijishe.com/plugin.php?id=k_misign:sign`（`k_misign-sign.html` 仍可渲染同一页面）
  - **注意**：当前站点签到页在正常返回完整 HTML 正文时可能携带 HTTP `500` 状态码，脚本已针对包含签到页特征标记的响应做容错处理。
- **签到提交接口**：`POST https://xsijishe.com/plugin.php?id=k_misign:sign&operation=qiandao`
  - 请求头：`Content-Type: application/x-www-form-urlencoded; charset=UTF-8`
  - 请求体：`formhash=<页面表单提取的 formhash>`
- **返回 JSON 关键字段**：
  - `code`：`"ok"`（签到成功）/ `"already"`（今日已签）
  - `signed`：`true` / `false`
  - `message`：提示信息
  - `lasted`（连续签到）、`days`（累计签到）、`mdays`（本月签到）、`rank`（今日排名）、`reward` / `lastreward`（积分奖励）
  - `todayq`（今日已签总人数）、`highestq`（历史最高人数）
  - `progress`：`{ label, hint, max, percent }`（称号、下一阶段提示与进度百分比）
- **页面关键 DOM 属性**：
  - 顶栏状态：`a.xsj-sign-top[data-sign-state="ready"|"done"]`、`[data-sign-label]`
  - 签到卡片：`.xsj-sign-hero`、`[data-sign-level]`、`[data-sign-hint]`、`[data-sign-progress]`、`[data-sign-lasted]`、`[data-sign-days]`、`[data-sign-mdays]`
  - 操作区域：`[data-sign-action]`、`form[data-sign-form]`、`[data-sign-result].xsj-sign-arrived`
  - 全站动态：`.xsj-sign-totals`（注：未签到时该区块仍包含“今日已签”文案，脚本已改为按表单/状态属性判定，避免误判）

---

## 常见问题

### 1. 提示“账号 Cookie 已失效或未登录”
Discuz! 的鉴权 Cookie 在密码修改、账号注销或到期后会失效。请重新在浏览器登录并抓取最新 Cookie 更新至 GitHub Secret。

### 2. 提示“HTTP 403 - 触发 Cloudflare 5秒盾/人机质询”
- **原因**：目标站点加固了安全防护策略，对公有云数据中心 IP 进行了严格的 Turnstile 质询。
- **解决方案**：
  - **方案 A（推荐，一键解决）**：在 GitHub Secrets 中添加变量 `USE_BROWSER=true`，切换为无头浏览器模式，自动执行 JS 质询过盾。
  - **方案 B**：配置 `VERCEL_PROXY_URL` 使用反向代理或配置 `PROXY` 使用住宅代理。
  - **方案 C**：在本地浏览器通过人机验证后，重新抓取带有最新 `cf_clearance` 字段的完整 Cookie 更新至 Secret（有效期一小时左右）。

### 3. GitHub Actions 没有准点执行
GitHub Actions 的定时触发任务受全局队列调度影响，通常会有数分钟至数十分钟的排队延迟，属平台正常现象。本项目已配置 12:30 自动兜底重试以保障签到成功率。

---

## 免责声明

- 本项目仅供 Python 网络编程与自动化测试技术交流使用，请勿用于商业目的或对目标站点发起过载请求。
- 目标论坛接口如发生升级变更，欢迎提交 Issue 或 Pull Request。
- 本项目遵循 [MIT License](LICENSE)。
