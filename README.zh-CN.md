# WPS云文档同步工具

语言：[English](README.md) | 简体中文

`wps-drive-sync` 是一个运行在 Windows/Linux 的 Python 工具，用于将一个或多个本地目录单向同步到 WPS 云文档。

当前推荐的正式运行方式是：

- 使用 WPS 企业自建应用完成接入
- 通过用户授权获取可见文档库列表
- 选择目标文档库并写回 `drive_id`
- 使用用户授权态执行 `bootstrap / once / watch`

这条链路已经完成真实联调，适合当前版本直接使用。

## 主要能力

- 单向同步：`local -> WPS`
- 支持单目录与多目录同步
- 多目录自动使用监听目录名作为远端前缀，避免同名文件互相覆盖
- 新文件上传、已映射文件更新上传
- 本地删除映射为 WPS 一级回收站
- 冲突时保留远端原文件，并上传本地冲突副本
- `watchdog + 周期性 reconcile` 混合同步模型
- 用户授权登录、文档库发现、配置回写、自检、状态查看

## 当前推荐架构

当前版本推荐使用：

- `sync.auth_mode = "user"`
- `doclibs bind` 绑定目标文档库
- `root_path` 指向文档库下的独立子目录

这样可以避免直接操作文档库根目录已有文件，也绕开当前“应用写盘授权模型仍需进一步确认”的限制。

## 运行前准备

### 1. 安装 Python

- 需要 Python 3.12 或更高版本

### 2. 创建 WPS 企业自建应用

在 WPS 开放平台创建企业自建应用，并记录：

- `app_id`
- `app_key`

建议优先确认应用已通过你所在租户的可用范围和审核流程。

### 3. 配置用户授权回调地址

在 WPS 开发者后台，把用户授权回调地址设置为你的本地回调地址，例如：

```text
http://127.0.0.1:17935/callback
```

如果你修改了配置文件中的 `redirect_host` 或 `redirect_port`，这里也要保持一致。

### 4. 配置应用权限

当前推荐至少申请这些权限：

- `kso.drive.readwrite`
- `kso.file.readwrite`
- `kso.file_permission.readwrite`
- `kso.doclib.read`

如果你还要使用回收站命令，建议额外确认：

- `kso.deleted_file.read`
- `kso.deleted_file.readwrite`

### 5. 准备本地待同步目录

建议第一次联调时：

- 使用一个专门的测试目录
- 把 `remote.root_path` 配成文档库下的独立子目录

不要一开始就把同步目标指向文档库根目录。

## 安装

### 方式 1：开发安装

```powershell
python -m pip install -e .
```

开发依赖：

```powershell
python -m pip install -e .[dev]
```

### 方式 2：直接运行仓库入口

如果本机 `pip install -e .` 时脚本入口冲突，可以直接使用：

```powershell
python .\run_sync.py <command>
```

## 配置文件

示例配置见 [docs/examples/config.example.toml](docs/examples/config.example.toml)。

发布前推荐从示例复制一份本地配置，例如：

```powershell
Copy-Item .\docs\examples\config.example.toml .\config.toml
```

然后重点填写这些字段：

### `[auth]`

- `app_id`
- `app_key`
- `enable_kso_sign`
- `redirect_host`
- `redirect_port`

### `[remote]`

- `drive_id`
  运行态最终主键。第一次可以先留空，后续用 `doclibs bind` 写回。
- `doclib_name`
  发现阶段的辅助字段。可以先留空。
- `root_path`
  同步到文档库里的目标子目录。建议使用独立路径，例如 `/team/docs/local-sync`。

### `[sync]`

- `auth_mode`
  当前推荐固定为 `user`
- `state_db_path`
  本地状态库路径，默认是 `.wps-drive-sync/state.db`

### `[watch]`

- `paths`
  本地监听目录列表
- `recursive`
- `debounce_seconds`
- `log_level`
  支持 `quiet / summary / standard / verbose`

`watch` 正常日志会统一带本地毫秒时间戳，格式为：

```text
YYYY-MM-DD HH:MM:SS.mmm
```

## 首次使用流程

### 第 1 步：登录用户授权

```powershell
python .\run_sync.py auth login --config .\config.toml
```

登录成功后，可以查看状态：

```powershell
python .\run_sync.py auth status --config .\config.toml
```

### 第 2 步：查看可见文档库

```powershell
python .\run_sync.py doclibs list --config .\config.toml
```

你会看到当前授权用户可见的文档库列表和对应 `drive_id`。

### 第 3 步：绑定目标文档库

推荐直接交互式绑定：

```powershell
python .\run_sync.py doclibs bind --config .\config.toml
```

绑定完成后，程序会把选中的 `drive_id` 写回配置。

如果你已经知道名称，也可以用：

```powershell
python .\run_sync.py doclibs resolve --config .\config.toml --name "目标文档库名称" --write-config
```

### 第 4 步：先做自检

```powershell
python .\run_sync.py doctor --config .\config.toml
```

推荐先确认这些检查通过：

- 配置可读取
- 用户已登录
- `watch.paths` 存在
- `drive_id` 已配置
- `/v7/doclibs` 可访问

### 第 5 步：初始化远端目录

```powershell
python .\run_sync.py bootstrap --config .\config.toml
```

这一步会确保目标同步目录和冲突目录存在。

### 第 6 步：执行一次同步

```powershell
python .\run_sync.py once --config .\config.toml
```

建议第一次先确认：

- 远端目标路径是你预期的子目录
- 没有碰到文档库已有内容
- 新增文件、修改文件能正确同步

### 第 7 步：启动常驻监听

```powershell
python .\run_sync.py watch --config .\config.toml
```

## 多目录同步

如果只配置一个监听目录：

- 本地 `report.docx -> 远端 report.docx`

如果配置多个监听目录：

- `C:/data/alpha/report.docx -> alpha/report.docx`
- `D:/data/beta/report.docx -> beta/report.docx`

如果多个监听目录的目录名相同，例如都叫 `shared`，程序会明确失败，避免不同来源文件被同步到同一远端路径。

## 同步语义

### 新文件

- 走 WPS 三步上传链路

### 已映射文件更新

- 复用已有 `file_id`
- 重新请求上传信息并提交新版本

### 本地删除

- 默认移动到 WPS 一级回收站

### 冲突

当远端和本地都发生更新时：

- 不覆盖远端原文件
- 本地版本上传到 `__local_sync_conflicts__`
- 当前记录标记为 `CONFLICT`

## 常用命令

```text
wps-drive-sync bootstrap --config <path>
wps-drive-sync once --config <path>
wps-drive-sync watch --config <path>
wps-drive-sync doctor --config <path>
wps-drive-sync sync status --config <path>

wps-drive-sync auth login --config <path>
wps-drive-sync auth status --config <path>
wps-drive-sync auth logout --config <path>

wps-drive-sync doclibs list --config <path>
wps-drive-sync doclibs resolve --config <path> [--name <doclib_name>] [--write-config]
wps-drive-sync doclibs bind --config <path>

wps-drive-sync drive grant --config <path>
wps-drive-sync drive status --config <path>

wps-drive-sync recycle list --config <path>
wps-drive-sync recycle restore --config <path> <file_id>
wps-drive-sync recycle purge --config <path> --target {second|permanent} <file_id...>
```

如果未安装脚本入口，可以全部替换成：

```powershell
python .\run_sync.py <command>
```

## 排障建议

### `doclibs list` 为空

优先检查：

- 是否已完成 `auth login`
- 当前授权用户是否真的能看到对应文档库
- `kso.doclib.read` 是否在当前授权范围内生效

### `doclibs list` 返回 `403 invalid_scope`

通常意味着当前用户 token 没带上 `doclib` 相关 scope。最常见的处理方式是：

```powershell
python .\run_sync.py auth logout --config .\config.toml
python .\run_sync.py auth login --config .\config.toml
```

### `watch` 启动后看不到日志

检查 `watch.log_level`：

- `quiet`：正常情况下不会打印
- `summary`：只打印同步摘要
- `standard`：打印摘要和关键路径
- `verbose`：额外打印事件明细和触发原因

### 想确认当前同步状态

```powershell
python .\run_sync.py sync status --config .\config.toml
```

## 参考文档

- [用户使用说明](docs/user-guide.md)
- [WPS OpenAPI 文档索引](docs/reference/wps-openapi-doc-index.md)
- [WPS 接口速查表](docs/reference/wps-openapi-quick-reference.md)
- [用户授权与盘授权备忘](docs/reference/wps-user-auth-drive-grant-notes.md)

WPS 官方文档：

- [认证与授权概述](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/summary)
- [企业自建应用授权流程](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/app-authorization/self-authorization-flow)
- [用户授权流程](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/user-authorization/flow)
- [获取用户 access_token](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/get-token/get-user-access-token)
- [刷新用户 access_token](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/get-token/refresh-user-access-token)
- [KSO-1 签名说明](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/api-description/signature-description)
- [云文档业务域概述](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/introduce)

## 开发与测试

运行测试：

```powershell
python -m pytest -q
```

查看帮助：

```powershell
python .\run_sync.py --help
```

## 发布说明

当前首个公开版本建议使用：

- 版本号：`0.1.0`
- Git 标签：`v0.1.0`

发布前可参考：

- [Changelog](CHANGELOG.md)
- [发布清单](docs/release-checklist.md)

## License

本项目使用 [MIT License](LICENSE)。
