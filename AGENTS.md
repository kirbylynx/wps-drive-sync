# AGENTS.md

本文件用于帮助后续进入仓库的代理快速理解项目边界、代码结构和开发约定。

## 项目名称

- 英文名：`wps-drive-sync`
- 包名：`wps_drive_sync`
- 中文名：`WPS云文档同步工具`

## 项目目标

实现一个运行在 Windows/Linux 的 Python 同步器，将一个或多个本地目录的文件单向同步到 WPS 云文档。

## 关键运行语义

- 同步方向：`local -> WPS`
- 删除策略：本地删除映射到 WPS 一级回收站
- 冲突策略：保留远端原文件，本地版本上传冲突副本
- 运行命令：`bootstrap/once/watch` 必须保持无交互
- 当前推荐运行态：`sync.auth_mode = "user"`
- 单目录同步保持原始相对路径；多目录同步自动使用监听目录名作为远端前缀
- 若多个监听目录重名，必须显式失败，不能自动猜测映射关系
- `doctor` 是当前推荐的排障入口，用于检查配置、登录态、目标盘和监听目录前置条件
- `sync status` 用于读取状态库汇总，回答“现在同步成什么样”
- `watch.log_level` 已支持 `quiet/summary/standard/verbose`，默认 `standard`

## 文档库发现约定

- 运行态主键是 `remote.drive_id`
- `remote.doclib_name` 仅用于发现阶段
- 文档库发现已确认不能只假设依赖应用授权
- 后续应按“应用授权 + 用户授权 + 目标盘授权给应用”的双授权模型推进
- `doclibs list/resolve/bind` 已建立在用户授权态之上
- 只有 `doclibs bind` 允许交互式选择
- `drive grant` 当前保留为应用写盘链路的实验性能力，不是用户态同步的默认前置

## 代码结构

- `src/wps_drive_sync/auth.py`
  - `TokenProvider`、`UserTokenProvider`、`KsoSigner`
- `src/wps_drive_sync/auth_store.py`
  - 用户授权态与盘授权态持久化
- `src/wps_drive_sync/oauth_callback.py`
  - 本地 OAuth 回调接收
- `src/wps_drive_sync/config.py`
  - TOML 解析、路径归一化、配置写回
- `src/wps_drive_sync/client.py`
  - WPS OpenAPI 封装（含 doclibs、drive/file/recycle）
- `src/wps_drive_sync/drive_grant_service.py`
  - 应用服务主体查询、盘开启分享、盘授权流程封装
- `src/wps_drive_sync/user_auth_service.py`
  - 用户授权 URL 构造、code 换 token、会话落盘
- `src/wps_drive_sync/resolver.py`
  - `doclib_name -> drive_id` 解析与异常策略
- `src/wps_drive_sync/state.py`
  - SQLite 状态持久化
- `src/wps_drive_sync/planner.py`
  - 同步动作规划
- `src/wps_drive_sync/sync_engine.py`
  - 单次同步执行
- `src/wps_drive_sync/watch_service.py`
  - watcher 事件聚合与循环
- `src/wps_drive_sync/cli.py`
  - 命令分发与运行期解析

## 开发约定

- 默认 TDD：先写失败测试，再写最小实现
- 不把 watcher 逻辑放入 `client.py`
- 不把远端请求逻辑放入 `planner.py`
- 不在 `once/watch/bootstrap` 中增加交互
- 不自动猜测重名文档库，必须显式失败
- 不把用户 token 直接写入手工维护的 TOML 配置
- 用户态运行时，不要求 `drive grant` 作为 `bootstrap/once/watch` 的硬前置

## 常用命令

```powershell
python -m pytest -q
python .\run_sync.py --help
python .\run_sync.py doclibs --help
python .\run_sync.py doctor --config .\config.toml
python .\run_sync.py sync status --config .\config.toml
python .\run_sync.py once --config .\config.toml
```

## 文档入口

- `README.md`
- `docs/user-guide.md`
- `docs/reference/wps-openapi-doc-index.md`
- `docs/reference/wps-openapi-quick-reference.md`
- `docs/reference/wps-user-auth-drive-grant-notes.md`
- `docs/superpowers/specs/2026-03-24-doclib-drive-resolution-design.md`
- `docs/superpowers/plans/2026-03-24-doclib-drive-resolution-implementation.md`
- `docs/superpowers/specs/2026-03-25-user-auth-drive-grant-design.md`
- `docs/superpowers/plans/2026-03-25-user-auth-drive-grant-implementation.md`
