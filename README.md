# OnlyU

Windows 本地消息白名单提醒器。常驻系统托盘，只为指定的微信联系人或群聊显示居中置顶提醒，点击确认后关闭。界面采用深蓝磨砂风格，带轻量动画，支持拖动、提示音、名单通知/静默切换和开机自启。

唉喂不要拿它做微信特别关心使好不好0 ~ 0

（项目名叫 OnlyU，至于这个 U 是谁，我不好说。）

[下载 Windows 版本](https://github.com/yeahlumos/onlyu/releases/latest) · [反馈问题](https://github.com/yeahlumos/onlyu/issues)

## 使用

1. 下载 Release 中的 `OnlyU-Windows-x64.zip`，解压到固定、可写入的文件夹，双击 `OnlyU.exe`。无需安装 Python。
2. 登录电脑微信。左键点击 OnlyU 托盘图标，在底部输入联系人完整备注名或群名，按回车或 `+` 添加。
3. 启动默认「暂停提醒」。切换到「普通提醒」，等待状态显示已绑定通知对象。
4. 将微信正常收进系统托盘。白名单新消息会显示居中提醒；多条消息排队，逐条点击「确认，已看到」。

关闭或移开配置面板只会收起界面，监听继续。右键托盘图标可退出。名单行可切换「通知 / 静默」，悬停显示删除按钮；最多同时启用五条规则。底部 `···` 菜单可设置提示音、关键词匹配和开机自启。

名单最多能放五个，最后只填了一个也很正常。嗯，很正常。

| 模式 | 行为 |
| --- | --- |
| 普通提醒 | 后台监听，允许自由打开微信，不改变微信窗口状态 |
| 严格专注 | 继续监听，并隐藏重新打开的微信主窗口；切回普通提醒后可正常打开 |
| 暂停提醒 | 不读取新消息；恢复时重新建立基线，不补报暂停期间的消息 |

开机自启默认关闭，开启后在当前用户登录 Windows 时启动，仍默认暂停。移动 EXE 后重新勾选一次以更新启动路径。`config.json` 自动保存在 EXE 旁，包含个人名单，不应上传或发给其他人。

## 支持范围

- Windows 10/11 x64，源码建议使用 Python 3.12 x64。
- 2026-12-06 在微信 **4.2.0.53** 上完成数据库密钥校验和独立新消息捕获验证。主程序的提醒排队、确认、模式切换和托盘后台流程由 `tools/check_runtime.py` 使用模拟数据库事件验证。其他微信版本需要实测，微信升级可能使适配失效。
- 微信须已登录，工具与微信通常均使用普通用户权限。无需打开聊天列表、会话置顶或启动讲述人。
- **QQ 暂不支持。** 严格专注是主窗口隐藏措施，不是系统级访问控制。

工具只新增白名单提醒，不修改微信自身的声音、通知或免打扰设置。微信原有通知仍由微信设置控制。

## 工作方式与本地数据

OnlyU 使用 [wechatauto-replica](https://github.com/fanyuantaier/wechatauto-replica) 的只读数据库模块，通过只读进程内存访问提取数据库密钥，再增量读取本地 SQLCipher 数据库。主程序不使用截图、OCR、UIA、幽灵窗口，不发送消息、不注入 DLL、不 Hook、不写微信进程内存。这些实现方式不构成对微信兼容性或账号风险的保证。

联系人昵称、备注或明确的 wxid/群号会解析为稳定账号标识。精确匹配遇到重名时拒绝绑定，需要改用 wxid/群号。关键词匹配绑定命中的对象；结果过多时要求缩小范围。名称未找到时会显示提示，其余成功绑定的规则继续工作。悬停顶部状态文字可查看错误原因。

监听新增数据库记录，不依赖未读红点。相同正文的不同新消息分别提醒。启动、重新启用联系人及暂停后恢复均只建立历史基线，不提醒旧记录。已识别的本人发送消息和系统消息不提醒；文件传输助手保留从手机同步的本人消息。群聊标题作为提醒来源，发送者无法解析时可能仍显示提醒。

第三方数据库模块会在 `%TEMP%/wechatauto_db/` 保存解密数据库缓存，并保存 DPAPI 保护的密钥缓存。OnlyU 不把消息正文写入应用日志或运行状态文件。未确认提醒仅在内存排队，退出即清空，不保证跨重启补报或送达。

默认每 1.5 秒轮询，延迟还包含微信落盘和数据库查询时间。账号切换后请重启工具并核对绑定。

## 源码运行

```powershell
git clone https://github.com/yeahlumos/onlyu.git
cd onlyu
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw app.py
```

数据库排查，需本机微信已登录：

```powershell
.venv\Scripts\python app.py --diagnose
.venv\Scripts\python tools\test_db_listen.py --check
.venv\Scripts\python tools\test_db_listen.py
```

独立监听工具在终端打印新消息，按 `Ctrl+C` 停止。它用于本机排查，不与主程序同时使用。`app.py --restore` 仅用于恢复早期实验版本遗留的窗口状态。

## 配置

配置由界面自动保存；手工修改后重启。模板见 `config.example.json`，发布包不包含任何个人配置。

| 字段 | 默认值 | 用途 |
| --- | --- | --- |
| `whitelist` | `[]` | 规则对象包含 `name`、`mode`、`enabled`；`exact` 为精确匹配，`contains` 为关键词匹配 |
| `poll_seconds` | `1.5` | 轮询间隔，0.8 至 10 秒 |
| `sound` | `false` | 系统提示音 |
| `mode` | `paused` | `normal`、`strict`、`paused` 三选一；每次启动回到暂停 |
| `popup_seconds` | `4` | 旧配置兼容字段，确认式提醒不使用自动关闭时间 |
| `session_list_names` | `会话`、`会话列表`、`Sessions` | 旧配置兼容字段，数据库监听不使用 |
| `unread_regex` | 见模板 | 旧配置兼容字段，数据库监听不使用 |

旧配置的 `strict_focus` 会在读取时迁移为 `mode`。

## 构建与测试

```powershell
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python -m unittest discover -s tests
.venv\Scripts\python tools\check_runtime.py
.venv\Scripts\python build_exe.py
```

构建输出为 `dist/OnlyU.exe`。动画精灵图由 `build_animation_assets.py` 从原始素材生成，构建脚本会自动调用它。打包仅包含所需数据库模块，不包含上游 GUI/OCR 自动化工具。许可证文本随 EXE 打包，位于单文件运行时解压的资源目录。

`tests/` 使用测试数据、可清理的注册表键和临时窗口，不发送微信消息。`tools/check_runtime.py` 验证隐藏面板后的监听、提醒排队确认、互斥模式和拖动，需要可用的 Windows 托盘会话。`tests/test_startup.py` 不改实际开机启动项；登录自启尚未通过重启 Windows 验证。

暂停时监听线程等待配置事件，不周期轮询数据库或写状态文件；普通模式不启动微信窗口检查定时器。动画仅在提醒显示时加载和播放，隐藏后释放精灵图。状态变化时写入 `runtime-status.json`，运行中无状态变化时最多每 30 秒写入一次。消息检测频率和动画帧率保持原配置。

## 项目结构

```text
app.py                       托盘、后台线程和信号转发
ui.py                        配置面板与居中确认提醒
animation.py                 透明动画，仅在提醒可见时运行
db_monitor.py                白名单解析和只读增量监听
core.py                      配置与消息数据结构
focus.py                     严格专注窗口管理与旧状态恢复
startup.py                   当前用户开机自启
build_exe.py / OnlyU.spec     Windows 单文件打包
build_animation_assets.py    动画素材转换
assets/                      图标、动画及原始素材
tests/                       自动化测试
tools/                       本机诊断与界面回归
third_party/                 依赖版本与许可证
```

`.venv/`、`.cache/`、`dist/`、个人配置、日志、数据库和密钥文件不进入 Git 仓库。缓存不是运行 EXE 的必要文件。

## 开源许可与素材

代码按 [GPL-3.0-only](LICENSE) 开源。第三方依赖与素材各自保留其权利，详见 [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)。动画素材的独立再分发许可不由本项目的代码许可证授予。贡献说明见 [CONTRIBUTING.md](CONTRIBUTING.md)。
