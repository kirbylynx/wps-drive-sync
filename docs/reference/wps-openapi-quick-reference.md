# WPS OpenAPI 速查表

本速查表用于开发时快速定位关键接口与调用顺序。

## 1. 目标文档库发现

### 1.1 列出团队文档库

- 方法：`GET`
- 路径：`/v7/doclibs`
- 用途：发现目标文档库，并从返回的 `drive.id` 解析运行所需 `drive_id`
- 命令映射：
  - `doclibs list`
  - `doclibs resolve`
  - `doclibs bind`

### 1.2 解析规则

- 如果配置已有 `remote.drive_id`，直接用
- 否则用 `remote.doclib_name` 调 `/v7/doclibs` 匹配
- 0 命中：失败并提示 `doclibs list`
- 多命中：失败并提示 `doclibs bind`
- 唯一命中：拿 `drive.id` 作为 `drive_id`

### 1.3 当前联调修正

- `/v7/doclibs` 即使调用成功，也不代表只靠应用授权就一定能看到目标文档库
- 当前项目已确认需要进一步补齐：
  - 用户授权
  - 目标盘授权给应用
- 详细说明见：
  - `docs/reference/wps-user-auth-drive-grant-notes.md`
  - `docs/superpowers/specs/2026-03-25-user-auth-drive-grant-design.md`

## 2. 认证与签名

### 2.1 access_token

- 方法：`POST`
- 地址：`https://openapi.wps.cn/oauth2/token`
- 模式：`client_credentials`

### 2.2 KSO-1

- 头：
  - `X-Kso-Date`
  - `X-Kso-Authorization`
- 参与签名：
  - Method
  - URI（含 query）
  - Content-Type
  - Date
  - Body SHA256

## 3. 同步主链路

### 3.1 上传链路

1. `POST /v7/drives/{drive_id}/files/{parent_id}/request_upload`
2. `PUT {store_request.url}`
3. `POST /v7/drives/{drive_id}/files/{parent_id}/commit_upload`

### 3.2 目录与索引

- 子项列表：`GET /v7/drives/{drive_id}/files/{parent_id}/children`
- 创建目录：`POST /v7/drives/{drive_id}/files/{parent_id}/create`

### 3.3 删除与回收站

- 删除文件：`POST /v7/drives/{drive_id}/files/{file_id}/delete`
- 回收站列表：`GET /v7/deleted_files`
- 回收站恢复：`POST /v7/deleted_files/{file_id}/restore`
- 批量删除：`POST /v7/deleted_files/batch_delete`

## 4. CLI 与接口映射

- `bootstrap`
  - 依赖已解析的 `drive_id`
  - 负责确保远端路径存在

- `once`
  - 执行一次 reconcile
  - 处理 create/update/recycle/conflict

- `watch`
  - 启动时先跑 `once`
  - 再进入 watcher + 周期 reconcile

- `doclibs list`
  - 直接展示文档库列表

- `doclibs resolve`
  - 按名称解析
  - `--write-config` 时写回 `remote.drive_id`

- `doclibs bind`
  - 交互式选择并写回配置

## 5. 配置优先级

`[remote]` 推荐字段：

- `drive_id`
- `doclib_name`
- `root_path`

优先级：

1. `drive_id`
2. `doclib_name`（通过 `/v7/doclibs` 解析）
3. 都没有则命令失败并提示先绑定

## 6. 最小联调顺序

1. `doclibs bind`
2. `bootstrap`
3. `once`
4. 验证更新
5. 验证删除进入回收站
6. `watch`
