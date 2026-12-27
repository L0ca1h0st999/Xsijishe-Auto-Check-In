# 司机社自动签到 (Xsijishe Auto Check-In)

基于 Python 的司机社论坛（Discuz! `k_misign` 插件）自动化打卡签到工具。支持单账号与多账号、双运行内核（轻量 HTTP / 无头浏览器 Playwright）、网络连通性诊断、代理配置、Vercel Edge 反向代理、异常隔离、防风控随机休眠与日期级幂等缓存。

> **部署优先级建议（重要）**：由于目标站点会不定期开启全站 Cloudflare 人机验证（`cf_clearance` 会同时绑定**出口 IP** 与 **User-Agent**），推荐优先使用 **方式一：本地 / 自建主机定时部署**；**方式二：GitHub Actions 云端部署** 适合站点未开启全站质询时期，或搭配**与浏览器同出口 IP 的固定代理 / Self-hosted Runner** 使用。

---

## 功能特性

- **双运行内核设计**：
  - **轻量 HTTP 模式（默认）**：基于 `requests`，零浏览器开销，1~3 秒完成打卡；配合匹配浏览器出口 IP 的代理与 `USER_AGENT`，即便站点开启 Cloudflare 质询也可在本地/自建主机稳定运行。
  - **无头浏览器模式（可选）**：基于 `Playwright`，适用于需在浏览器环境加载页面的场景。
- **多账号与独立隔离**：支持换行或 `&&` 分隔多账号配置，各账号独立执行，单账号异常不影响其他账号。
- **动态令牌与请求头同步**：自动从新版签到页（`plugin.php?id=k_misign:sign`）提取 `formhash`，通过 `POST` + JSON 接口打卡（兼容旧版 `k_misign` 页面）；并根据 `USER_AGENT` 自动同步 `sec-ch-ua` 主版本号。
- **异常状态码与中文拦截识别**：兼容签到页返回 HTTP `500` 但携带有效 HTML 正文的情况，并能准确识别英文 / 中文 Cloudflare 验证页（如 `Just a moment...`、`请稍候…`）。
- **网络诊断与健康检查**：内置出网 IP、目标 DNS 解析、TCP 延迟与网关状态探测（探测请求不带 Cookie，若显示 403 仅供参考）。
- **丰富的签到统计**：输出用户名、连续签到、签到称号、积分奖励、累计天数、本月签到、今日排名与连签进度提示。

---

## 准备工作：获取 Cookie 与 User-Agent

在电脑端浏览器中登录司机社论坛（`https://xsijishe.com`）后抓取：

1. 打开浏览器登录 [司机社](https://xsijishe.com/)（如出现 Cloudflare 验证，请先手动完成）。
2. 按 `F12` 打开开发者工具，切换到 **Network（网络）** 标签页。
3. 刷新或访问 [签到页面](https://xsijishe.com/plugin.php?id=k_misign:sign)（旧链接 `k_misign-sign.html` 仍可访问）。
4. 点击任意 `xsijishe.com` 请求（如 `plugin.php?id=k_misign:sign`）。
5. 在 **Headers（标头）** -> **Request Headers（请求标头）** 中复制：
   - **`Cookie`**：整串复制。基础鉴权通常包含 `*_saltkey` 与 `*_auth`（例如 `dzddd0718a8dac_2132_saltkey`、`dzddd0718a8dac_2132_auth`）；若站点开启 Cloudflare 验证，必须同时包含 **`cf_clearance`**。
   - **`User-Agent`**：完整复制浏览器 UA（**非常关键**，必须与抓 Cookie 时使用的浏览器一致，否则 `cf_clearance` 会校验失败并返回 `HTTP 403`）。

> **安全提醒**：请勿将自己的真实 Cookie、代理账号密码或个人公网 IP 提交到公开仓库、Issue 或 README 中。

### `COOKIE_XSIJISHE` 配置格式

- **单账号（直接粘贴完整 Cookie）**：
  ```text
  dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; ...
  ```
- **单账号（自定义昵称 / 可选指定模式或单账号 UA）**：
  ```text
  user=我的账号; ua=Mozilla/5.0 ...; cookie=dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; ...
  ```
- **多账号（换行或 `&&` 分隔）**：
  ```text
  user=账号A; cookie=dzddd0718a8dac_2132_...;
  user=账号B; cookie=dzddd0718a8dac_2132_...;
  ```
- 支持的单账号行内可选参数：`user=`、`cookie=`、`proxy=`、`ua=`/`user_agent=`、`mode=http|browser`、`vercel_url=`、`worker=`、`base_url=`。

---

## 方式一：本地 / 自建主机定时部署（推荐，最稳定）

适合常开的个人电脑、NAS、软路由或云服务器，出口 IP 固定且可控，配合 `.env` 与系统定时任务即可长期稳定运行。

### 1. 克隆仓库并安装依赖

支持标准 `Python` 或 `uv`（推荐）：

```bash
git clone https://github.com/your-username/Xsijishe-Auto-Check-In.git
cd Xsijishe-Auto-Check-In

# 方式 A：uv（推荐）
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt  # Windows: .venv\Scripts\python.exe

# 方式 B：标准 Python
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt  # Windows: .venv\Scripts\pip.exe install -r requirements.txt
```

如需运行单元测试，改为安装 `requirements-dev.txt` 后执行 `pytest -v`；如需启用 Playwright 无头浏览器模式，额外安装 `playwright` 并执行 `playwright install chromium`。

### 2. 配置环境变量（区分海外网络与国内网络）

在项目根目录创建 `.env` 文件（已在 `.gitignore` 中忽略，Linux/macOS 请执行 `chmod 600 .env`）：

#### A. 海外网络 / 直连环境（无需代理）

```dotenv
COOKIE_XSIJISHE='dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; cf_clearance=zzzzzz; ...'
USER_AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/1xx.0.0.0 Safari/537.36'
```

#### B. 国内网络 / 需代理环境（必须配置代理）

将以下代理地址替换为你本地或局域网代理的实际地址（如 HTTP 代理 `http://127.0.0.1:7890` 或 `http://127.0.0.1:10808`），**确保代理出口 IP 与你在浏览器获取 `cf_clearance` 时的出口 IP 一致**：

```dotenv
HTTP_PROXY=http://127.0.0.1:7890
HTTPS_PROXY=http://127.0.0.1:7890
ALL_PROXY=http://127.0.0.1:7890
NO_PROXY=localhost,127.0.0.1,::1,.local,192.168.0.0/16,10.0.0.0/8
PROXY=http://127.0.0.1:7890
COOKIE_XSIJISHE='dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; cf_clearance=zzzzzz; ...'
USER_AGENT='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/1xx.0.0.0 Safari/537.36'
```

> **常见提示**：运行 `checkIn_Xsijishe.py` 前，脚本会自动同步 `USER_AGENT` 对应的 `sec-ch-ua` 主版本号；请确认 `.env` 中的 `USER_AGENT` 与抓 Cookie 的浏览器完全一致（如 `Chrome/159.0.0.0`），否则容易因默认值不匹配触发 `HTTP 403`。

### 3. 手动测试运行

**Linux / macOS：**
```bash
set -a; source .env; set +a
.venv/bin/python checkIn_Xsijishe.py
```

**Windows PowerShell：**
```powershell
# 如需代理（国内网络）
$env:PROXY = "http://127.0.0.1:7890"
$env:HTTP_PROXY = "http://127.0.0.1:7890"
$env:HTTPS_PROXY = "http://127.0.0.1:7890"

$env:USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/1xx.0.0.0 Safari/537.36"
$env:COOKIE_XSIJISHE = "dzddd0718a8dac_2132_saltkey=xxxxxx; dzddd0718a8dac_2132_auth=yyyyyy; ..."
.venv\Scripts\python.exe checkIn_Xsijishe.py
```

### 4. 配置定时任务（每天两次 + 日志持久化）

#### Linux 方案 A：`systemd --user` 定时器（推荐，尤其适合 Arch Linux 等无默认 cron 的系统）

1. 在项目根目录创建包装脚本 `run_checkin.sh`（按需修改 `APP_DIR`，执行 `chmod 700 run_checkin.sh`）：
   ```bash
   #!/usr/bin/env bash
   set -euo pipefail

   APP_DIR="/path/to/Xsijishe-Auto-Check-In"
   LOG_DIR="${APP_DIR}/logs"
   LOG_FILE="${LOG_DIR}/checkin.log"

   mkdir -p "$LOG_DIR"
   cd "$APP_DIR"

   if [[ -f "${APP_DIR}/.env" ]]; then
     set -a
     source "${APP_DIR}/.env"
     set +a
   fi

   {
     echo "=========================================="
     echo "[START] $(date '+%Y-%m-%d %H:%M:%S %Z')"
     EXIT_CODE=0
     "${APP_DIR}/.venv/bin/python" "${APP_DIR}/checkIn_Xsijishe.py" || EXIT_CODE=$?
     echo "[END]   $(date '+%Y-%m-%d %H:%M:%S %Z') (exit=${EXIT_CODE})"
     echo "=========================================="
     echo ""
     exit "$EXIT_CODE"
   } >> "$LOG_FILE" 2>&1
   ```
   *(可选)* 执行 `echo 'run_checkin.sh' >> .git/info/exclude`，避免影响 `git status`。

2. 创建 `~/.config/systemd/user/xsijishe-checkin.service`：
   ```ini
   [Unit]
   Description=Xsijishe Daily Auto Check-In
   Wants=network-online.target
   After=network-online.target

   [Service]
   Type=oneshot
   WorkingDirectory=/path/to/Xsijishe-Auto-Check-In
   ExecStart=/path/to/Xsijishe-Auto-Check-In/run_checkin.sh
   TimeoutStartSec=180
   ```

3. 创建 `~/.config/systemd/user/xsijishe-checkin.timer`（示例：每天 `08:30` 与 `12:30`）：
   ```ini
   [Unit]
   Description=Run Xsijishe Daily Auto Check-In twice a day (08:30 and 12:30)

   [Timer]
   OnCalendar=*-*-* 08:30:00
   OnCalendar=*-*-* 12:30:00
   RandomizedDelaySec=60
   Persistent=true

   [Install]
   WantedBy=timers.target
   ```

4. 启用定时器并开启 `linger`（**关键**：若不开启 linger，断开 SSH / 注销登录会话后定时器不会准点触发）：
   ```bash
   systemctl --user daemon-reload
   systemctl --user enable --now xsijishe-checkin.timer
   sudo loginctl enable-linger "$USER"

   # 常用排查命令
   systemctl --user list-timers xsijishe-checkin.timer
   systemctl --user start xsijishe-checkin.service
   tail -n 40 /path/to/Xsijishe-Auto-Check-In/logs/checkin.log
   ```

#### Linux 方案 B：`cron`（Debian / Ubuntu / CentOS 等）

执行 `crontab -e`，添加（假设已创建上述 `run_checkin.sh`）：
```cron
30 8,12 * * * /path/to/Xsijishe-Auto-Check-In/run_checkin.sh
```

#### Windows：任务计划程序

可编写 `run_checkin.ps1` 加载环境变量并将输出追加到 `logs\checkin.log`，在“任务计划程序”中创建每日触发器（如 `08:30` 与 `12:30`），操作程序填写 `powershell.exe`，参数填写 `-NoProfile -ExecutionPolicy Bypass -File "C:\path\to\run_checkin.ps1"`。

---

## 方式二：GitHub Actions 云端定时部署（备选 / 免服务器）

### 适用范围与重要限制

- GitHub Actions 定时任务默认运行在微软 Azure 公共云机房中，**每次运行出口 IP 都会变化**。
- **当站点未开启全站 Cloudflare 质询时**（直接返回 `HTTP 200`）：GitHub Actions 配合 Vercel Edge 反代即可免服务器自动签到。
- **当站点开启全站 Cloudflare 质询时**（返回 `HTTP 403`，标题 `Just a moment...` / `请稍候…`）：
  - **能否通过设置 `PROXY` + `cf_clearance` 在 GitHub Actions 上正常运行？**
    - **原则上可以，但有严格前提**：`PROXY` 必须是一个稳定可用的代理，且**其出口 IP 必须与你在浏览器通过 Cloudflare 验证时的出口 IP 完全一致**，同时配置完全一致的 `USER_AGENT` 与包含最新 `cf_clearance` 的 `COOKIE_XSIJISHE`。
    - **否则（未配 `PROXY`，或代理出口 IP 与过验证时不同）**：即便填写了最新的 `USER_AGENT` 和 `cf_clearance`，仍会因出口 IP 不匹配被 Cloudflare 拦截（返回 `HTTP 403` / `请稍候…`）。
    - 另外，`cf_clearance` 本身具有时效性，过期后仍需重新在浏览器获取并更新 Secret。
- **进阶折中方案（Self-hosted Runner）**：如果你希望保留 GitHub Actions 的网页日志与调度管理界面，同时避开机房动态 IP，可以将自己的常开主机注册为仓库的 **Self-hosted Runner**，并把工作流的 `runs-on` 指向它。

### 1. Fork 并启用 Actions

1. 点击本仓库右上角 **Fork**。
2. 进入 Fork 仓库的 **Actions** 页面，如提示未启用则点击 **"I understand my workflows, go ahead and enable them"**。
3. 工作流内置：每天北京时间 `08:30` 与 `12:30` 双定时触发、日期级幂等缓存（当日全成功后跳过二次执行）、每月 `heartbeat` 分支保活。

### 2. 配置 Secrets / Variables

进入 **Settings** -> **Secrets and variables** -> **Actions** -> **New repository secret**：

| Secret / Variable 名称 | 是否必需 | 说明 |
| :--- | :--- | :--- |
| `COOKIE_XSIJISHE` | **必需** | 论坛登录 Cookie（含 `*_saltkey`、`*_auth`，过 CF 盾时含 `cf_clearance`） |
| `USER_AGENT` | **推荐** | 与获取 Cookie 的浏览器完全一致的 User-Agent（自动同步 `sec-ch-ua`） |
| `PROXY` | 可选 | 自定义 HTTP/SOCKS5 代理（如需在 Actions 中配合 `cf_clearance` 使用，须与过盾时同一出口 IP） |
| `USE_BROWSER` | 可选 | 设为 `true` 启用 Playwright 无头浏览器模式，默认 `false` |
| `VERCEL_PROXY_URL` | 可选 | Vercel Edge 反向代理域名（如 `https://your-proxy.vercel.app`） |

### 3. 可选：Vercel Edge 反向代理配置

新版 `k_misign` 接口校验 `Origin` / `Referer` 必须为 `https://xsijishe.com`。
- 仅配置简单 `rewrites` 会在浏览器模式下触发 `请求无效或无签到权限，请刷新后重试`，且可能出现 `/` 返回 `404`。
- 普通 Serverless Function 反代会经由美东节点二次出网，容易触发 Cloudflare `403`。
- 推荐使用 **Vercel Edge `routes` + `transforms`**（由边缘节点直转并改写请求头）：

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

脚本在浏览器模式（`USE_BROWSER=true`）走反代域名时，会自动将页面 HTML 中的 `<base href="https://xsijishe.com/" />` 改写为反代域名，以确保前端 `sign-ui.js` 同源校验正常通过。

---

## 签到接口协议说明（2026 改版）

新版司机社 `k_misign` 插件（`Discuz! X3.5`，由 `sign-ui.js` 驱动）已切换为表单 + JSON 协议：

- **签到页地址**：`GET https://xsijishe.com/plugin.php?id=k_misign:sign`（`k_misign-sign.html` 仍渲染同一页面）
  - **注意**：站点签到页在返回完整 HTML 正文时可能携带 HTTP `500` 状态码，脚本已针对包含签到页特征标记的响应做容错处理。
- **签到提交接口**：`POST https://xsijishe.com/plugin.php?id=k_misign:sign&operation=qiandao`
  - 请求头：`Content-Type: application/x-www-form-urlencoded; charset=UTF-8`
  - 请求体：`formhash=<页面表单提取的 formhash>`
- **返回 JSON 关键字段**：
  - `code`：`"ok"`（签到成功）/ `"already"`（今日已签）/ `"denied"`（`Origin`/`Referer` 或权限校验失败）
  - `signed`：`true` / `false`
  - `message`：提示信息
  - `lasted`（连续签到）、`days`（累计签到）、`mdays`（本月签到）、`rank`（今日排名）、`reward` / `lastreward`（积分奖励）
  - `todayq`（今日已签总人数）、`highestq`（历史最高人数）
  - `progress`：`{ label, hint, max, percent }`（称号、下一阶段提示与进度百分比）
- **页面关键 DOM 属性**：
  - 顶栏状态：`a.xsj-sign-top[data-sign-state="ready"|"done"]`、`[data-sign-label]`
  - 签到卡片：`.xsj-sign-hero`、`[data-sign-level]`、`[data-sign-hint]`、`[data-sign-progress]`、`[data-sign-lasted]`、`[data-sign-days]`、`[data-sign-mdays]`
  - 操作区域：`[data-sign-action]`、`form[data-sign-form]`、`[data-sign-result].xsj-sign-arrived`
  - 全站动态：`.xsj-sign-totals`（注：未签到时该区块也包含“今日已签”文案，脚本已改为按表单/状态属性判定，避免误判）

---

## 常见问题

### 1. 提示“账号 Cookie 已失效或未登录”
Discuz! 的鉴权 Cookie 在密码修改、账号注销或到期后会失效。请重新在浏览器登录并抓取最新 `Cookie` 更新至 `.env` 或 GitHub Secret。

### 2. 诊断日志显示 `HTTP 403`，但下方却签到成功了？
网络诊断步骤发起的是**不带 Cookie 的探测请求**，因此当站点开启 Cloudflare 质询时探测行会显示 `HTTP 403 [Cloudflare 5秒盾拦截（未带 Cookie 探测，仅供参考）]`；只要正式签到请求携带了同出口 IP + 匹配 `USER_AGENT` 的有效 `cf_clearance`，仍可正常完成签到。

### 3. 正式签到也返回 `HTTP 403` / `页面标题: 请稍候…`
请按顺序排查：
1. `USER_AGENT` 是否与获取 Cookie 的浏览器**完全一致**（尤其是 Chrome 主版本号）。
2. 执行脚本的**出口 IP** 是否与获取 `cf_clearance` 时**完全一致**（GitHub Actions 机房动态 IP 与本地浏览器 IP 不同，几乎必然触发 403）。
3. `cf_clearance` 是否已过期；过期需在浏览器重新验证后更新。
4. 如希望长期省心，推荐切换至 **方式一：本地 / 自建主机定时部署**。

### 4. `systemd --user` 定时器断开 SSH 后没有执行？
请确认已执行一次 `sudo loginctl enable-linger "$USER"`，并通过 `loginctl show-user "$USER" -p Linger` 确认输出为 `Linger=yes`。

### 5. 本地 `gh` CLI 排查 GitHub Actions 时卡住无输出？
在国内网络环境中，`gh` CLI 不会继承 Git 的 `http.https://github.com.proxy` 配置。执行 `gh` 命令前请显式设置 `HTTP_PROXY` / `HTTPS_PROXY`，并建议配合超时控制防止命令长期挂起。

---

## 开发者测试

```bash
uv venv .venv
uv pip install --python .venv/bin/python -r requirements-dev.txt
.venv/bin/pytest -v
```

---

## 免责声明

- 本项目仅供 Python 网络编程与自动化测试技术交流使用，请勿用于商业目的或对目标站点发起过载请求。
- 目标论坛接口如发生升级变更，欢迎提交 Issue 或 Pull Request。
- 本项目遵循 [MIT License](LICENSE)。
