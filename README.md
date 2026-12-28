# 洛讯

洛尘的计算机网络小学期

当前仅包含开发骨架。Electron、电脑网页和手机网页共用 Vue 3 + TypeScript 入口，已挂载 Pinia 和哈希路由。Django + DRF + Channels 通过 Uvicorn 提供 ASGI 入口。没有业务页面、API、WebSocket 业务路由或数据表；客户端不请求后端。

## Windows 本地启动

基准环境：Node.js 24、npm 11、Python 3.12、MySQL 8.x。以下 PowerShell 命令均从仓库根目录执行。首次安装：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
npm.cmd --prefix client ci
```

分别在不同终端按需运行（Ctrl+C 停止服务）：

```powershell
# 电脑网页：打开 Vite 输出的本机地址
npm.cmd --prefix client run dev

# 桌面：类型检查、构建并在 Electron 中打开本地页面
npm.cmd --prefix client run desktop

# 后端：仅监听回环地址，访问 http://127.0.0.1:8000/ 应返回 404
.\.venv\Scripts\python.exe -m uvicorn config.asgi:application --app-dir server --port 8000
```

客户端应显示“洛讯 / 项目骨架 · 暂无业务功能”。手机预览时，在授权的可信局域网内用以下命令**替代**默认网页启动命令，将示例 IP 换成本机实际局域网 IPv4，在手机浏览器打开输出的网络地址。不要向公网开放开发服务器。

```powershell
npm.cmd --prefix client run dev -- --host 192.168.1.100
```

## 检查

```powershell
npm.cmd --prefix client run smoke
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe server/manage.py check
```

`smoke` 构建客户端并在隐藏的 Electron 窗口验证 Vue 挂载，成功后自动退出。空路由启动不访问数据库，不能代替数据库验证。

### MySQL（独立检查）

在本机准备专用数据库和有权访问该库的账号。通过当前进程环境变量设置 `MYSQL_HOST`（默认 127.0.0.1）、`MYSQL_PORT`（3306）、`MYSQL_DATABASE` 和 `MYSQL_USER`（均默认 luoxun）、`MYSQL_PASSWORD`（无默认凭据）。不要提交真实密码。示例使用交互输入，不把密码写入命令历史：

```powershell
$env:MYSQL_PASSWORD = (Get-Credential -UserName 'luoxun' -Message '输入本地项目数据库密码').GetNetworkCredential().Password
try {
    .\.venv\Scripts\python.exe server/manage.py check --database default
} finally {
    Remove-Item Env:MYSQL_PASSWORD
}
```

未配置账号时可能返回 1045；未建库时可能返回 1049。工程不会自动创建数据库或回退到 SQLite。开发阶段 `DJANGO_SECRET_KEY` 未指定时每次启动随机生成，启用持久会话前须由环境提供稳定值。正式部署另见[技术文档](docs/项目技术文档.md)。
