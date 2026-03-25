# WPS 用户授权与盘授权备忘

**更新时间：** 2026-03-25

本文用于记录当前项目在真实联调中得到的授权模型修正，避免后续继续沿用“只靠应用授权即可发现并操作目标文档库”的错误前提。

## 关键结论

当前项目按以下结论推进：

1. 获取文件盘/文档库列表，不能只依赖应用授权
2. 需要用户授权，才能获取用户可见范围内的文件盘/文档库
3. 用户授权后访问 `/v7/doclibs`，从 `items[].drive.id` 获取目标 `drive_id`
4. 在拿到目标 `drive_id` 之后，还需要先对该盘开启分享，再把目标盘授权给应用
5. 应用在获得盘级授权前，不应假设可以对目标盘执行上传、更新、删除
6. 完成盘授权后，应用授权的 `/v7/doclibs` 才能看到该应用已获授权的盘

## 当前确认的授权顺序

当前按以下顺序实现最稳妥：

1. 用户授权
2. 使用用户授权访问 `GET /v7/doclibs`
3. 从 `data.items[].drive.id` 选择目标 `drive_id`
4. 使用应用授权访问 `GET /v7/service_principals/current`
5. 读取 `data.id` 作为应用服务主体 `subject_id`
6. 对目标盘调用 `POST /v7/drives/{drive_id}/open_link`
7. 对目标盘调用 `POST /v7/drives/{drive_id}/permissions/batch_create`
8. 把 `subject_id` 作为授权主体写入 `subjects`
9. 授权完成后，再由应用授权访问 `/v7/doclibs` 验证该盘已可见

## 已确认的关键接口

- 用户发现文档库：
  - `GET /v7/doclibs`
  - 关键字段：`data.items[].drive.id`
- 获取当前应用服务主体：
  - `GET /v7/service_principals/current`
  - 关键字段：`data.id`
- 盘开启分享：
  - `POST /v7/drives/{drive_id}/open_link`
- 盘批量授权：
  - `POST /v7/drives/{drive_id}/permissions/batch_create`

## 当前证据

### 1. 真实联调现象

- 使用应用授权 token 调用 `GET /v7/doclibs`
- 在补齐分页参数后，接口可返回 `200`
- 但返回 `items=[]`
- 使用用户授权 token 调用 `GET /v7/doclibs`
- 若未授予 `kso.doclib.read` 或 `kso.doclib.readwrite`
- 会返回 `403`，并提示 `invalid_scope`

这说明：

- 基础调用链路正常
- 但资源可见范围和授权 scope 都可能不足

### 2. 官方文档与共享页面线索

共享页面：

- https://365.kdocs.cn/wiki/l/0lcqFcgd2yOmPg/

通过浏览器实际访问，页面标题为：

- `使用应用授权-方式获取团队文档方案-上传模块`

这一标题与后续确认的信息结合后，说明：

- “上传模块”可走应用授权
- 但“文档库发现/盘授权”需要补足用户侧资源可见与盘级授权链路

### 3. 可匿名获取的页面元数据

从页面元数据接口可以拿到：

- 文档标题
- 所属空间 `drive_id`

示例元数据接口：

- `GET https://365.kdocs.cn/wiki/api/km/kuid/meta?kuid=0lcqFcgd2yOmPg&is_record=true`

这证明页面属于某个实际存在的团队知识空间，但并不能替代开放平台授权流程本身。

## 当前对项目的影响

需要把原来的单一授权模型修正为：

- 应用授权
- 用户授权
- 盘开启分享
- 目标盘授权给应用

## 后续开发要求

- `doclibs` 命令必须从“应用直列文档库”改为“用户授权后列文档库”
- 需要在实现里显式补上：
  - `/v7/service_principals/current`
  - `/v7/drives/{drive_id}/open_link`
  - `/v7/drives/{drive_id}/permissions/batch_create`
- `bootstrap/once/watch` 只能消费已经完成授权准备的运行态
- 用户 token 与盘授权状态不写进手工维护的 TOML，而是保存在本地状态库

## 相关文档

- [认证与授权概述](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/summary)
- [云文档业务域概述](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/introduce)
- [内部共享页：使用应用授权-方式获取团队文档方案-上传模块](https://365.kdocs.cn/wiki/l/0lcqFcgd2yOmPg/)
- [双授权模型设计](../superpowers/specs/2026-03-25-user-auth-drive-grant-design.md)
- [双授权模型实施计划](../superpowers/plans/2026-03-25-user-auth-drive-grant-implementation.md)
