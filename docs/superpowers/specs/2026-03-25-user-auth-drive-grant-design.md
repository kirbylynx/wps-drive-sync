# 用户授权与盘授权设计

**日期：** 2026-03-25

**目标：** 修正当前“仅靠企业自建应用授权即可发现并操作目标文档库”的错误前提，把项目调整为“应用授权 + 用户授权 + 目标盘授权给应用”的双授权模型，同时保持同步主链路 `bootstrap/once/watch` 无交互、可自动化运行。

## 背景

目前仓库已经实现：

- 企业自建应用 `access_token` 获取
- 可选 KSO-1 签名
- `doclibs list/resolve/bind`
- 基于 `drive_id` 的同步主链路

但真实联调中出现了一个关键现象：

- 使用应用授权获取的租户级 token 调用 `GET /v7/doclibs`
- 接口可返回 200
- 但 `items=[]`

结合最新确认的信息，当前更合理的结论是：

1. 获取用户可见的文件盘/文档库列表，需要用户授权，而不只是应用授权
2. 用户授权后访问 `/v7/doclibs`，应从 `data.items[].drive.id` 取得目标 `drive_id`
3. 用户选定目标文档库并拿到 `drive_id` 之后，需要先对该盘开启分享
4. 随后要把目标盘授权给应用服务主体
5. 应用只有在获得盘级资源授权后，才能对对应盘执行上传、更新、删除等操作
6. 盘授权完成后，应用授权的 `/v7/doclibs` 才能看到该应用已获授权的盘

## 已确认事实

### 1. 当前实现的“应用授权直列文档库”假设不可靠

联调证据：

- `GET /v7/doclibs` 在补齐分页参数后能正常返回 200
- 但当前租户下返回为空

这说明：

- 问题不在基础 HTTP 调用、token 获取、签名算法
- 更可能在资源可见范围或授权模型

### 2. 共享页面标题与讨论信息指向“上传模块仅是应用授权方案的一部分”

通过浏览器实际打开共享页面可见标题：

- `使用应用授权-方式获取团队文档方案-上传模块`

这更像是在说明：

- “上传动作”可以走应用授权
- 但“目标盘发现”和“盘授权给应用”可能是另一条链路

### 3. 当前需要采用双授权模型

本项目后续按以下模型设计：

- 应用授权：
  - 用于服务端应用身份
  - 获取租户级能力
  - 负责最终执行上传/提交/删除等 OpenAPI 操作
- 用户授权：
  - 用于获取用户可见的文件盘/文档库
  - 让用户明确选择目标文档库
  - 触发“盘开启分享”和“将目标盘授权给应用”
- 盘授权：
  - 通过应用服务主体 `subject_id` 接入目标盘权限体系
  - 作为应用后续操作目标盘的准入前置条件

## 当前确认的精确流程

### 配置阶段闭环

当前确认的首次配置闭环如下：

1. 用户授权
2. 使用用户授权调用 `GET /v7/doclibs`
3. 从 `data.items[].drive.id` 获取目标 `drive_id`
4. 使用应用授权调用 `GET /v7/service_principals/current`
5. 读取 `data.id` 作为应用服务主体 `subject_id`
6. 对目标盘调用 `POST /v7/drives/{drive_id}/open_link`
7. 对目标盘调用 `POST /v7/drives/{drive_id}/permissions/batch_create`
8. 在 `subjects` 中传入应用服务主体 `subject_id`
9. 授权成功后，由应用授权再次调用 `/v7/doclibs`
10. 验证目标盘已经出现在应用可见范围

### 运行阶段闭环

运行阶段只消费以下已经准备好的状态：

- 目标 `drive_id`
- 有效的应用授权
- 已完成的盘级授权

## 设计目标

本次设计需要同时满足：

1. 首次使用体验清晰
   - 用户能一步步完成授权、选盘、绑定

2. 同步主链路无交互
   - `bootstrap`
   - `once`
   - `watch`
   不能在运行时弹窗、浏览器跳转或等待人工输入

3. 自动化运行可行
   - 首次授权完成后，后续可定时或常驻运行

4. 失败信息可诊断
   - 能明确区分：
     - 没有用户授权
     - 没有目标盘授权
     - 没有 `drive_id`
     - token 过期

## 非目标

- 本轮不做双向同步
- 不在 `once/watch/bootstrap` 内部引入临时交互
- 不默认自动为所有可见盘申请授权
- 不假设所有租户都允许完全无人值守地完成首次用户授权

## 核心结论

### 1. 运行态主键仍然是 `remote.drive_id`

即便引入用户授权，真正进入同步主链路后，仍然只认：

- `remote.drive_id`

原因：

- 远端核心 API 仍然以 `drive_id` 为资源边界
- 文档库名称可能变化
- 状态库与映射关系也更适合用 `drive_id`

### 2. 用户授权与盘授权只属于“配置阶段”

正式区分两个阶段：

- 配置阶段
  - 用户授权
  - 列出可见文档库
  - 选择目标文档库
  - 授权目标盘给应用
  - 写回配置与本地状态
- 运行阶段
  - `bootstrap`
  - `once`
  - `watch`
  - `recycle ...`

运行阶段只能消费已经准备好的状态，不能再要求人工介入。

### 3. `doclibs` 命令需要从“应用发现”调整为“用户发现”

后续的 `doclibs list/resolve/bind` 不应再默认使用租户级 app token 直接列盘，而应改成：

- 依赖用户授权态
- 使用用户可见范围拉取文档库
- 在目标选定后，串起盘授权动作

## 推荐用户路径

### 路径 A：推荐路径（首次使用）

适用用户：

- 第一次配置
- 不知道 `drive_id`
- 需要从可见文档库中选择目标

流程：

1. 配置 `app_id`、`app_key`
2. 执行 `auth login`
3. 浏览器完成用户授权
4. 程序保存用户授权状态
5. 执行 `doclibs bind`
6. 程序列出用户可见文档库
7. 用户选择目标文档库
8. 程序写回 `remote.drive_id`
9. 执行 `drive grant`
10. 程序调用 `/v7/service_principals/current` 获取 `subject_id`
11. 程序调用 `/v7/drives/{drive_id}/open_link`
12. 程序调用 `/v7/drives/{drive_id}/permissions/batch_create`
13. 再执行 `bootstrap`
14. 再执行 `once/watch`

### 路径 B：半自动路径（已知盘名）

适用用户：

- 不知道 `drive_id`
- 但知道文档库名称

流程：

1. `auth login`
2. `doclibs resolve --name <name> --write-config`
3. `drive grant`
4. `bootstrap`
5. `once/watch`

### 路径 C：高级路径（已知 `drive_id`）

适用用户：

- 已通过别的渠道获得目标 `drive_id`
- 且已完成用户授权、盘授权

流程：

1. 填入 `remote.drive_id`
2. 确保本地已有有效用户授权状态
3. 确保目标盘已授权给应用
4. 直接执行 `bootstrap/once/watch`

重要说明：

- 路径 C 仍不能跳过“盘授权给应用”
- 它只是跳过“交互选择文档库”

## CLI 设计

### 新增命令组：`auth`

#### `auth login`

用途：

- 启动用户授权流程
- 在浏览器中引导用户完成授权
- 在本地保存用户 token / refresh token / 过期时间

期望形式：

```text
auth login --config <path>
```

#### `auth status`

用途：

- 查看当前是否已有用户授权
- 显示授权用户、过期时间、刷新状态

期望形式：

```text
auth status --config <path>
```

#### `auth logout`

用途：

- 清理本地用户授权状态

期望形式：

```text
auth logout --config <path>
```

### 调整命令组：`doclibs`

#### `doclibs list`

新语义：

- 读取当前用户授权态
- 列出用户可见的文档库/文件盘

如果未授权：

- 直接失败
- 提示先执行 `auth login`

#### `doclibs resolve`

新语义：

- 在用户可见文档库范围内按名称解析

#### `doclibs bind`

新语义：

- 列出用户可见文档库
- 交互选择
- 写回 `remote.drive_id`
- 可选顺带记录 `doclib_name`

### 新增命令组：`drive`

#### `drive grant`

用途：

- 把目标盘授权给应用

形式建议：

```text
drive grant --config <path>
drive grant --config <path> --drive-id <drive_id>
```

行为：

- 默认读取 `remote.drive_id`
- 如果命令显式传入 `--drive-id`，则以命令行为准
- 调用 `/v7/service_principals/current` 获取应用 `subject_id`
- 调用 `/v7/drives/{drive_id}/open_link`
- 调用 `/v7/drives/{drive_id}/permissions/batch_create`
- 授权成功后，把授权状态写入本地状态库

#### `drive status`

用途：

- 检查当前目标盘是否已经授权给应用

形式建议：

```text
drive status --config <path>
```

## 配置与本地状态设计

### 配置文件只保存“配置”，不保存用户敏感 token

配置文件建议继续保存：

- `auth.app_id`
- `auth.app_key`
- `auth.enable_kso_sign`
- `remote.drive_id`
- `remote.doclib_name`
- `remote.root_path`

新增建议字段：

```toml
[auth]
app_id = ""
app_key = ""
enable_kso_sign = true
redirect_host = "127.0.0.1"
redirect_port = 17935
```

说明：

- `redirect_host/redirect_port` 用于本地回调服务
- 如果后续官方文档要求固定回调地址，可在这里显式配置

### 用户授权态与盘授权态存入本地状态库

不建议把以下内容直接写入 `config.toml`：

- 用户 access token
- refresh token
- token 过期时间
- 盘授权票据

建议存入本地状态库或独立本地凭据存储。

推荐优先方案：

- 继续复用 SQLite
- 新增专门表：
  - `user_auth_session`
  - `drive_grants`

原因：

- 与现有本地状态管理方式一致
- 便于过期刷新
- 便于命令间共享
- 避免把高敏感信息写入手工维护的 TOML

## 模块设计

### `auth.py`

从当前“只有 app token provider”扩展为两类能力：

- `TenantTokenProvider`
  - 当前已有
  - 对应企业自建应用授权
- `UserTokenProvider`
  - 新增
  - 负责用户授权 token、refresh token、刷新逻辑

建议把当前 `TokenProvider` 在语义上重命名为租户级 provider。

### 新增 `auth_store.py`

职责：

- 保存用户授权状态
- 保存盘授权状态
- 查询 token 是否过期
- 支持刷新后的 token 落盘

### 新增 `oauth_callback.py`

职责：

- 本地启动临时 HTTP 回调服务
- 接收用户授权回调
- 把 `code` 交给授权服务换 token

### 新增 `user_auth_service.py`

职责：

- 构造用户授权 URL
- 启动浏览器
- 完成 code 换 token
- 刷新 token

### 新增/扩展 `drive_grant_service.py`

职责：

- 获取当前应用服务主体 `subject_id`
- 对目标盘开启分享
- 对目标盘执行授权给应用
- 查询当前盘授权状态

### `client.py`

职责调整：

- 保持对 WPS OpenAPI 的封装
- 允许按调用场景选择使用：
  - app token
  - user token

建议避免把“用户授权流程控制”直接写进 `client.py`。

### `cli.py`

新增职责：

- `auth login/status/logout`
- `drive grant/status`

并调整：

- `doclibs ...` 改为依赖用户授权
- `bootstrap/once/watch` 在启动前检查：
  - `drive_id` 已配置
  - 用户授权状态存在
  - 目标盘授权已完成

## 错误处理设计

需要显式区分以下错误：

### 1. 未完成用户授权

提示：

- 请先执行 `auth login`

### 2. 用户授权已过期且刷新失败

提示：

- 请重新执行 `auth login`

### 3. 未配置目标 `drive_id`

提示：

- 请先执行 `doclibs bind`
- 或手工配置 `remote.drive_id`

### 4. 目标盘未授权给应用

提示：

- 请执行 `drive grant`

### 5. 目标盘授权存在但当前用户无访问权限

提示：

- 请确认授权用户是否对该盘仍有可见权限

## 测试设计

至少覆盖：

### 授权链路

- 用户授权 URL 构造
- 回调接收 `code`
- code 换 token
- refresh token 刷新
- 本地授权状态持久化

### 文档库发现

- 未授权时 `doclibs list` 失败并提示
- 授权后列出文档库
- 按名称解析唯一命中
- 重名冲突显式失败

### 盘授权

- `drive grant` 成功写入本地状态
- `drive status` 正确展示当前状态
- 未授权盘时 `once/bootstrap/watch` 失败并给出明确引导

### 运行期

- 已完成授权后 `bootstrap/once/watch` 保持无交互

## 风险与待确认项

以下点仍需以官方文档或真实租户联调最终确认：

1. 用户授权的准确协议
   - 预计是 OAuth2 授权码模式
   - 但仍需确认官方字段、scope、refresh 规则

2. “盘授权给应用”的准确接口与参数
   - 当前业务结论已确认使用：
     - `/v7/drives/{drive_id}/open_link`
     - `/v7/drives/{drive_id}/permissions/batch_create`
   - 但 `role_id` 取值、`subject_type` 取值、是否总是必须先 `open_link`，仍需联调最终核对

3. 用户 token 与 app token 的接口适用边界
   - 哪些接口必须 user token
   - 哪些接口必须 tenant/app token
   - 哪些接口可能二者都可用

## 最终结论

本项目正式修正为“双授权模型”：

- 应用授权负责服务端执行能力
- 用户授权负责资源可见范围
- 盘开启分享与盘授权负责把目标资源授予应用

一句话概括：

> 先让用户登录并选盘，再把目标盘授权给应用，最后才进入长期无人值守的同步阶段。
