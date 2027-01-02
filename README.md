# 洛讯 · LuoXun

局域网实验小组工作台：Electron 桌面软件、电脑网页和手机网页共用 Vue 3 + TypeScript 界面，Django REST Framework、Channels 与 MySQL 负责消息、文件和在线表格。仅用于授权的课程环境，不是公网服务。

## 从新克隆启动（Windows PowerShell）

在仓库根目录运行。验证环境为 Node.js 24、npm 11、Python 3.12、MySQL 8.3、Windows x64。先在 MySQL 上准备独立的 utf8mb4 数据库和仅有该库建表、迁移及读写权限的本地账号。自动测试需要独立 `test_<库名>` 库及相应权限。不要使用管理员账号运行项目，不要指定已有业务库作为测试库。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r server/requirements.txt
npm.cmd --prefix client ci
npm.cmd --prefix client run build
if (!(Test-Path .env)) { Copy-Item .env.example .env }
```

在本机 `.env` 填写 `MYSQL_DATABASE`、`MYSQL_USER`、`MYSQL_PASSWORD`、`MYSQL_PORT`，设置稳定的随机 `DJANGO_SECRET_KEY`（至少 48 字节随机值）。进程环境变量优先。保持 `.env`、证书私钥、数据库和用户文件在 Git 之外。**已有本机配置不要覆盖。**

```powershell
.\.venv\Scripts\python.exe server/manage.py check --database default
.\.venv\Scripts\python.exe server/manage.py migrate
.\.venv\Scripts\python.exe scripts/serve.py
```

打开 http://127.0.0.1:8000/ 。同一个 Uvicorn 进程提供网页、REST 和 WebSocket。前端重建后重启服务。前端热更新可另开终端 `npm.cmd --prefix client run dev`，Vite 代理本机 8000 端口。仅本机回环使用 HTTP。

- **桌面**：另开终端 `npm.cmd --prefix client run desktop`，在登录页填写服务地址。首次运行可能下载 Electron 运行时。`node scripts/portable.cjs` 从已构建的网页与本机 Electron 创建 `client/dist-portable/` 下的 Windows 便携目录并自检。分发**整个目录**，不是单个 exe，保留 Electron 与 Chromium 的许可文件。接收端以可用新文件名在 NTFS 上保存。
- **多机和手机**：参照[局域网启动](docs/局域网启动.md)，替换最后一条启动命令为 `... scripts/serve.py --lan 本机私网IPv4`。仅在授权设备核验并信任测试 CA 后使用 HTTPS 地址；不要把数据库暴露到局域网。不要用 `localhost` 或多个浏览器窗口代替真机互测。

## 使用顺序

1. 各端分别创建账号（密码 8–128 字符）。在“消息 → ＋ 好友”中搜用户名，接收者在通讯录中同意。点击好友发起单聊；选两名以上好友新建群聊。聊天按服务端序号显示，未确认消息可用原编号重试，向上加载历史。会话输入框下方提供「文件、文件夹、图片」按钮：附件作为带进度条的消息发送到当前会话，群聊成员均可接收和预览；图片发送前可点击缩略图查看原图，图片上限 20 MiB；桌面端文件和文件夹沿用分块续传，文件夹按钮在网页端不可用。
2. 在“文件”选择好友，发送文件。网页上限 20 MiB，保存后重新选取该文件复核；桌面上限 512 MiB，分块大小 4 MiB。文件中心、聊天输入框和每个协作空间各自一次保留一个任务。断线重连后核对分块；应用重启后使用原账号点击继续。文件校验通过才显示“已验证”。可定期执行 `server/manage.py expire_uploads` 清理失效分块。
3. 在“协作”新建空间，输入用户名邀请，成员接受后协作。空间内包含在线表格、文档与导图、共享资源三个入口。表格点击格子在编辑栏输入，回车或换格保存；可清空及增删行列。不同格保留，同格按服务端最终修订，已删除目标拒绝写入。离线草稿仅留在当前界面内存，离开或刷新前确认保存。每表最多 200 行 × 52 列，单格 1000 字符，编码后快照限 512 KiB。
4. 顶部「实时连接中断，正在重连…」只在已建立的 WebSocket 真实断开或首次重连失败时显示，登录握手阶段不会闪现；窗口重新可见、重新聚焦或网络恢复时会立即重连。
5. 系统公告、新消息、好友/群聊/协作邀请和主要操作结果统一在右上角以弹窗提醒；同一时间只显示最新一条，后续提醒覆盖旧提醒，关闭前不会自动消失。旧提醒保留在左侧「信箱」中并带未读标记，可在信箱查看或标为已读；信箱记录按当前服务器和账号保存在本机，最多保留 200 条。

### 界面主题（海蓝白 / 守岸人）

- **切换方式**：主题切换收在“我的状态与主题”弹窗中，不占用登录页或工作台主界面；登录后点击侧边栏底部的当前账号即可一并修改在线状态与界面主题。选择保存在本机 `localStorage` 的 `luoxun:theme`，刷新、重登与独立管理控制台共用当前主题。首次打开默认使用守岸人主题；曾经选择过海蓝白的设备继续沿用本机保存的偏好。
- **海蓝白**：以海蓝与留白为主，左侧为带说明的垂直主导航，右侧消息、文件、协作采用统一的面板、按钮、表格与弹层样式；字体保留中文宋体标题与清晰的无衬线正文。
- **守岸人 · 星海回响**：登录封面裁自库洛游戏《鸣潮》[守岸人官方壁纸](https://wutheringwaves.kurogames.com/zh-tw/main/news/detail/1482)，侧栏静态立绘来自 [Genshin Builds 守岸人图鉴](https://genshin-builds.com/en/wuthering-waves/characters/shorekeeper)，均以本地 WebP 加载。导航和气泡使用星芒、蓝蝶装饰，手机底栏不显示大幅立绘。原画权利归原权利人所有，公开分发前请核实许可。蓝蝶与星轨为独立 SVG/CSS 动效，遵循系统“减少动态效果”设置。
- **名言**：登录封面与登录后的侧边栏固定展示“相信奇迹的人，本身和奇迹一样了不起！-----洛尘”。
- **设定参考**：守岸人（The Shorekeeper）为《鸣潮》黑海岸的守护者；主题取其沉静、守望的气质，以及蓝蝶、星图、潮汐、花房钢琴等视觉线索（[官方角色档案](https://wutheringwaves.kurogames.com/zh-tw/main/news/detail/1425)、[官方 1.3 版本角色介绍](https://wutheringwaves.kurogames.com/en/main/news/detail/1398)）。

### 历史版本查看与恢复（选做 20）

更新服务端后先执行 `migrate`（`collab.0004_document_versions`）、重新构建前端并重启单个 Uvicorn 进程。

- **在线表格**：编辑器右上角「历史版本」列出全部修订（操作者、时间、操作摘要）。「查看」按修订日志回放该版本的只读快照；「恢复」以所选快照生成一个**新修订**并广播，其他客户端经修订流/快照自动同步，无需刷新。恢复不删除后续修订记录，行列 ID 永不复用。
- **协作文档**（富文本/Markdown/导图）：编辑器顶部「历史版本」列出每次保存的版本。「查看」重建该版本的只读预览（富文本为沙箱 HTML、Markdown 为渲染预览、导图为 SVG）；「恢复」由客户端构建目标版本的完整 Yjs 快照提交服务端，服务端开启新 epoch 并将其存为快照修订，所有成员检测到 epoch 变化后自动重建文档。恢复会丢弃各端未保存的本地修改，确认弹窗会提示。
- 文档恢复快照限 3 MiB；表格历史快照沿用 512 KiB 编码上限。版本列表分页加载，成员资格在每次查询、恢复时重新校验。

### 文档导出与删除

- **导出**：富文本点击「导出 Word (.docx)」，通过 docx 库在本地生成可编辑的 Word 文档。Markdown 导出 `.md`，思维导图导出 `.svg`。在线表格和文档的创建者可从列表或编辑器删除自己的内容，删除会清除历史版本。便携版更新需重新打包并切换至新目录。
- **删除**：仅创建者可删除文档（文档列表行与编辑器顶部均有「删除」按钮，其他成员不可见）。删除需要确认，服务端校验创建者身份；删除后所有成员的界面即时关闭该文档并提示，历史版本一并删除，不可撤销。迁移前创建、未记录创建者的旧文档由空间所有者删除。

### 协作文档与思维导图（选做 14）

更新代码后执行 `migrate`、重新构建前端并重启单个 Uvicorn 进程。在「协作 → 选择空间 → 文档与导图」选择类型并新建，即可进入编辑器；标题会预填“未命名…”（可修改，清空时仍使用默认名）。支持导出 `.docx`，不支持 Word 导入、旧版 `.doc` 导出或 PDF 排版。

- **富文本文档**：所见即所得段落、标题 1–3、字体、字号（9–48 pt）、加粗、斜体、下划线、删除线、文字颜色、荧光高亮、对齐、项目符号/编号列表、引用、代码块和表格（增删行列、合并拆分、表头）。支持撤销/重做与清除格式。粘贴 HTML 会去掉脚本、图片、链接和外部属性，不能直接拖入图片。
- **Markdown**：CodeMirror 源码编辑、工具栏（标题、强调、列表、引用、代码、链接、表格）、实时预览与编辑/分栏/预览切换、撤销/重做、`.md` 下载。预览禁用原始 HTML、外部图片和脚本，链接仅允许 http(s)。
- **思维导图**：添加子主题/同级主题、选中后在编辑框修改文字、删除分支、拖动主题改变父分支、折叠/展开、5 组颜色与加粗、向右/向下布局、拖动画布平移、滚轮缩放、适应画布、撤销/重做。

文档由 Yjs 共享更新合并，经 REST 逐版本保存，提交后 WebSocket 通知其他成员拉取。参与者心跳显示正在打开同一文档的成员（最多 40 秒超时清理）。支持多人合并编辑，但离线草稿只在当前打开页面内存中，刷新会丢失未提交内容；每份文档累计更新上限 16 MiB，单次更新 1 MiB。历史版本恢复通过新 epoch 的完整快照实现，携带旧 epoch 的提交会被服务端拒绝并触发重新同步。退出空间或被移除后，后续查询、提交、读取、下载、恢复和删除均会重新校验成员资格。

### 好友在线状态（第 1 项进阶）

更新服务端后先执行 `.\.venv\Scripts\python.exe server/manage.py migrate`、重新构建前端并重启单个 Uvicorn 进程。点击左下角当前账号（手机端底部导航）打开「我的状态」，可选择**在线、离线、自定义**。自定义状态为 1–30 个字符；好友收到状态变更后无须刷新，通讯录和单聊标题同步更新。

- 用户的可选状态偏好保存在 `UserPresence`，实际展示结合当前 WebSocket 连接：仍有连接时显示所选在线/离线/自定义，最后一个连接断开后显示离线；重新登录或重连自动恢复保存的自定义状态。
- 同一账号多连接只计一次在线；`presence.changed` 只发送给本人和已确认好友，不推送给陌生人。重新连接后若状态事件丢失，`GET /api/v1/friends` 会返回最新实际状态。
- 连接登记沿用当前单进程内存通道层，只支持一个 Uvicorn worker；若以后改为多 worker，需将在线连接登记迁移到共享存储。手动选择「离线」只隐藏在线状态和自定义内容，不会关闭实时连接，仍能接收消息。

### 管理员控制台（独立入口）

更新后先安装新增的 `psutil==7.2.2`（见 `server/requirements.txt`），执行 `migrate`、`npm.cmd --prefix client run build` 并重启单个 Uvicorn 进程。

1. **创建管理员**（密码不写入仓库或命令行参数）：

```powershell
$env:LX_ADMIN_PASSWORD = '至少8位的强密码'
.\.venv\Scripts\python.exe server/manage.py set_admin sysadmin_lx --create
Remove-Item Env:LX_ADMIN_PASSWORD
```

已有普通账号可用 `set_admin 用户名` 提升；`--revoke` 撤销管理员身份但保留普通账号；`--reset-password` 配合 `LX_ADMIN_PASSWORD` 重置密码。管理员账号同时具备 `is_staff` 与 `is_superuser`。

2. **进入方式**：浏览器访问 `http://127.0.0.1:8000/#/admin`（局域网地址同理），使用管理员账号登录独立控制台；控制台跟随当前界面主题，海蓝白下为浅色大屏、守岸人主题下为深蓝大屏。桌面端先用管理员账号登录普通工作台，再点击左侧「管理」按钮进入。普通账号访问时显示“需要管理员权限”；所有 `/api/v1/admin/*` 接口均由服务端校验 `IsAdminUser`，匿名请求返回 401，普通用户返回 403。
3. **实时监测与数据大屏**：管理员通过 `WS /ws/admin`（30 秒一次性票据）连接，服务端每 2 秒采集并推送样本；首屏通过 `GET /api/v1/admin/overview` 获取当前状态和最近 60 个采样点，连接断开自动重连并在离线期间降级为轮询。大屏展示在线用户 / WebSocket 连接数、注册用户、群聊、今日与累计消息、完成传输、已保存文件、对象目录大小、协作空间 / 表格 / 文档 / 资源数；CPU / 内存 / 进程 RSS / 线程 / 运行时长、磁盘占用、数据库版本与响应延迟、API 请求总数 / 错误数 / 平均耗时 / 每分钟速率、Python / Django 版本与 Git 短提交。支持全屏显示与手机窄屏布局。
4. **指标范围**：所有数值来自当前服务进程与同机操作系统（psutil、Django 数据库查询、内存请求计数、在线连接统计），不是多机集群监控；历史曲线只保留最近 60 个采样点，服务重启后清空。截图见 [管理员数据大屏](docs/screenshots/admin-dashboard.png)。
5. **系统设置**：管理员在控制台右侧修改并保存，保存后即写入数据库、记录操作审计并通过 `config.changed` 通知在线客户端：
   - 站点名称（1–30 字）：显示在登录页、侧边栏和普通工作台；
- 系统公告（0–300 字）：以右上角弹窗提醒显示在所有在线工作台；用户手动关闭后按服务器与账号记在本地（浏览器/桌面端 localStorage），刷新和重新登录不再重复弹出，公告内容仍保留在信箱历史中；管理员更换公告内容后重新提醒；
   - 开放新用户注册（开关）：关闭后登录页隐藏注册入口，服务端也会拒绝 `/auth/register`；未登录页面每 8 秒拉取公开配置，管理员重新开放后无需刷新即可恢复入口；
   - 上传上限（1–512 MiB）：影响服务端新文件 / 文件夹上传初始化上限；桌面端文件夹封装能力上限仍为 512 MiB。

   设置通过 `GET/PUT /api/v1/admin/settings` 读写，操作记录通过 `GET /api/v1/admin/audit` 查询（保存在 `OpsAudit` 表）。公开接口 `GET /api/v1/config` 只返回上述四项设置，不要求登录。管理员连接、采样任务和实时广播同样依赖单进程内存通道层，仍只支持一个 Uvicorn worker。

### 协作空间共享资源（选做 13）

更新服务端后先执行 `.\.venv\Scripts\python.exe server/manage.py migrate`，重新构建前端并重启服务。进入「协作 → 选择空间 → 共享资源」。所有已加入的成员均可上传、下载、重命名、移动和删除，邀请未接受者没有访问权。变更通过 WebSocket 通知，重连及前台定期同步会重新读取清单。

- 「新建目录」可逐级浏览；搜索限当前目录。上传同名文件自动编号，不覆盖。移动、改名遇到重名或并发改动会提示重新选择。删除对全员生效，非空目录不能直接删除。删除移除资源条目与下载入口，不物理清除服务端文件对象。
- 网页传输上限 20 MiB；桌面端支持至 512 MiB，上传文件夹作为一个整包保存，不在库内展开。桌面任务按账号和空间保留，返回原空间可继续；网页请勿刷新或切换空间。不要上传包含密钥的目录。

### 桌面端文件夹传输（选做 8、11）

桌面端进入「文件」→ 选择好友 →「选文件夹发送」。桌面接收者点击「保存文件夹」，在保存对话框输入**不存在的新目录名**。不要发送包含私钥、密码或无关隐私的目录，隐藏文件也会发送。

网页端在聊天、文件中心或共享资源点击「下载 ZIP」，可接收传输包不超过 20 MiB 的文件夹（HTTPS 或本机回环）。浏览器校验传输包和各文件后，本地生成保留原目录结构的 ZIP。聊天和文件中心需重选下载的原始 ZIP 复核，匹配后才按原传输包摘要提交回执；刷新后复核可能重新读取原包。共享资源无需回执。发送文件夹或接收更大的包请用桌面端。

客户端先在本机生成快照，记录相对路径、空目录、文件大小与逐文件 SHA-256。传输按快照字节计进度，断点继续发送同一份快照；源目录后续更改需重新发送。接收端验证整包摘要，在临时目录还原并逐文件回读校验，再发布目录和提交回执。界面显示整包摘要。发送端需预留一份快照空间，接收端需预留传输包和还原目录两份空间。

含清单共 ≤512 MiB，清单 ≤4 MiB，最多 10,000 个条目、64 层、相对路径 ≤1,024 个 UTF-16 代码单元；受本机文件系统限制。不支持链接、特殊文件、Windows 非法名称及大小写冲突路径，不保留权限和时间戳。

## 验证与记录

```powershell
.\.venv\Scripts\python.exe -m pip check
Push-Location server
..\.venv\Scripts\python.exe manage.py test --keepdb
Pop-Location
node --test client/src/files/desktop.test.cjs client/src/files/folder.test.cjs client/src/collab/sheet.test.mjs client/src/docs/sync.test.mjs client/src/docs/mindmap.test.mjs
npm.cmd --prefix client run smoke
```

以下命令需要**独立测试环境**的 8000 服务已启动，会生成合成账号、聊天、表格和文件，不要在正式库运行。浏览器脚本另需 Python Playwright 和 Microsoft Edge；桌面脚本用实际 Electron、合成文件和模拟选择框，注入一次请求失败，不等同真实断网。

```powershell
python -X utf8 scripts/browser_test.py
python -X utf8 scripts/docs_test.py
python -X utf8 scripts/history_test.py
python -X utf8 scripts/presence_test.py
$env:LX_ADMIN_USERNAME='测试管理员用户名'; $env:LX_ADMIN_PASSWORD='测试管理员密码'; python -X utf8 scripts/admin_test.py
Push-Location client
$env:ELECTRON_RUN_AS_NODE=$null
.\node_modules\.bin\electron.cmd electron/integration.cjs
.\node_modules\.bin\electron.cmd electron/integration.cjs --folder
.\node_modules\.bin\electron.cmd electron/integration.cjs --folder --library
Pop-Location
```

`scripts/admin_test.py` 会修改系统设置并在结束时恢复原值，只应在隔离测试库运行；若使用 `LX_TEST_ORIGIN` 可指向非 8000 端口。默认未设置管理员账号变量时脚本不会运行。

- [四项性能测量与复算](docs/性能测试.md) · [验收步骤与实测范围](docs/验收指南.md)
- [原始技术设计和落地差异](docs/项目技术文档.md) · [开发记录与采集说明](docs/开发记录.md)

## 过程采集（VS Code）

项目的 [工作区设置](.vscode/settings.json) 已启用 **Session Control** 自动保存和 **RECAP**（Copilot Interaction Archiver）本地采集。VS Code 中安装的两个扩展见 [推荐扩展](.vscode/extensions.json)；具体版本、自检过程与覆盖限制见 [采集插件自检记录](docs/采集自检记录.md)。

- 用 VS Code 打开项目根目录，确认状态栏有 `Session Control Auto-Save On` 和 `Archiver: Local Only`。
- Session Control 已配置监听 `codex` 与 `copilot`，会话保存到 `.chat/`。本次实测验证的是在项目根目录运行的 Codex CLI；以后使用 Copilot Chat 需先登录，并在 `.snapshots/` 重新验证聊天采集。
- RECAP 将文件保存差异写入 `.archiver_shadow/`，将粘贴事件写入 `.snapshots/_paste_events.jsonl`；已固定为本地模式并关闭上传。
- 每次收工运行 `.\.venv\Scripts\python.exe -B scripts/check_collection.py` 核对采集结果。`.chat/`、`.snapshots/`、`.archiver_shadow/` 与 `_paste_events.jsonl` 不纳入 Git，但必须原样保留并放入每日工程压缩包。
- DeepSeek Harness/DeepSeek 会话不被这两个插件直接采集，仍需保存可获取的原始会话作为人工补充；不要把这些补充文件冒充插件日志。

框架负责视图、路由、数据库事务、鉴权组件、通信和构建；项目代码实现好友审批、消息顺序与去重、断点校验、表格有序修订、文档增量同步和多端恢复。主要第三方项目：[Vue](https://vuejs.org/)、[Electron](https://www.electronjs.org/)、[Django](https://www.djangoproject.com/)、[DRF](https://www.django-rest-framework.org/)、[Channels](https://channels.readthedocs.io/)、[Simple JWT](https://django-rest-framework-simplejwt.readthedocs.io/)、[WhiteNoise](https://whitenoise.readthedocs.io/)、[Uvicorn](https://www.uvicorn.org/)、[cryptography](https://cryptography.io/)、[MySQL](https://www.mysql.com/)。文档编辑使用 GitHub 开源组件 [Tiptap](https://github.com/ueberdosis/tiptap)、[Yjs](https://github.com/yjs/yjs)、[CodeMirror](https://github.com/codemirror/dev)、[y-codemirror.next](https://github.com/yjs/y-codemirror.next) 和 [markdown-it](https://github.com/markdown-it/markdown-it)（均为 MIT 许可，通过 npm 锁文件固定版本）；思维导图画布与同步组件为项目内 Vue/SVG 实现。依赖版本见 npm 锁文件和后端冻结清单，分发时遵守各依赖许可。
