# 文档库发现与 Drive 解析设计

**日期：** 2026-03-24

**目标：** 为 `wps-drive-sync` 增加“从团队文档库列表发现目标文档库，并解析出最终 `drive_id`”的能力，同时保持同步主流程稳定、可脚本化、可无人值守运行。

## 背景

当前项目的同步链路已经以 `drive_id` 为核心标识运行：

- `bootstrap`
- `once`
- `watch`
- `recycle ...`

但从用户体验角度看，`drive_id` 通常并不是用户天然知道的信息。根据当前产品讨论，用户主要能通过“获取团队文档库列表”接口来发现目标文档库，并从返回的 `drive.id` 中得到最终需要的 `drive_id`。

当前设计前提：

- 团队文档库列表接口为：`GET /v7/doclibs`
- 返回中的 `drive.id` 可作为后续同步流程所需的 `drive_id`

说明：

- 以上字段语义已经在产品讨论中确认
- 真正实现时仍需对照官方文档的最新字段名做最终校验

## 设计目标

本次设计希望同时满足三类用户：

1. 高级用户
   - 已知 `drive_id`
   - 希望直接配置并运行

2. 半熟悉用户
   - 不知道 `drive_id`
   - 但知道目标文档库名称
   - 希望程序自动解析

3. 首次使用用户
   - 既不知道 `drive_id`
   - 也不确定文档库名称是否唯一
   - 需要交互式列出文档库进行选择

## 非目标

- 不在同步主命令中引入隐式交互
- 不在 `once/watch/bootstrap` 中临时弹窗询问用户选择文档库
- 不在运行阶段继续依赖 `doclib_name` 作为主标识
- 不自动猜测同名文档库的正确目标

## 核心结论

### 1. 运行态仍然以 `drive_id` 为唯一主键

无论用户是通过什么方式发现目标文档库，最终同步主流程都应当固化为：

- `remote.drive_id`

原因：

- 当前所有同步 API 都围绕 `drive_id`
- 文档库名称可读但不稳定，可能改名
- `drive_id` 更适合状态持久化和无人值守执行

### 2. 文档库发现是“配置阶段”能力，不是“运行阶段”能力

同步命令：

- `bootstrap`
- `once`
- `watch`

都应该保持无交互、可预测、可自动化。

交互式行为只应出现在显式配置命令中，例如：

- `doclibs bind`

### 3. 支持混合式用户路径

正式采用混合式方案：

- 直接配置 `drive_id`
- 通过 `doclib_name` 自动解析
- 通过交互式选择文档库完成绑定

## 用户使用方案

### 路径 A：高级用户直接配置 `drive_id`

适用用户：

- 已经明确知道目标 `drive_id`
- 或者通过别的方式提前拿到了它

流程：

1. 用户在配置中填入 `remote.drive_id`
2. 直接执行 `bootstrap`
3. 执行 `once`
4. 执行 `watch`

特点：

- 最稳定
- 最适合自动化
- 但不适合大多数第一次使用的用户

### 路径 B：按文档库名称解析

适用用户：

- 知道目标文档库名称
- 不知道 `drive_id`
- 希望保持非交互式

流程：

1. 用户在配置中填入 `remote.doclib_name`
2. 执行 `doclibs resolve --name <name>`
3. 程序查询 `GET /v7/doclibs`
4. 如果唯一命中，则输出并可选写回 `drive_id`
5. 用户继续执行 `bootstrap/once/watch`

特点：

- 适合脚本和部署
- 无需交互
- 名称重名时必须显式失败

### 路径 C：交互式选择文档库

适用用户：

- 第一次使用
- 不知道 `drive_id`
- 也不确定文档库名称是否唯一

流程：

1. 用户执行 `doclibs bind`
2. 程序调用 `GET /v7/doclibs`
3. 列出所有可见文档库
4. 用户输入序号选择
5. 程序把对应 `drive_id` 写回配置
6. 用户再执行 `bootstrap/once/watch`

特点：

- 首次体验最好
- 对普通用户最友好
- 但不适合无人值守运行

## 推荐用户路径

### 默认推荐

推荐把首次上手路径设计为：

1. 用户填写 `app_id` / `app_key`
2. 执行 `doclibs bind`
3. 交互选择文档库
4. 程序写回 `remote.drive_id`
5. 用户执行 `bootstrap`
6. 用户执行 `once`

### 自动化推荐

对于自动化或服务部署，推荐：

1. 直接写入 `drive_id`
2. 或者写入 `doclib_name`
3. 用 `doclibs resolve --write-config` 预解析
4. 之后只运行无交互同步命令

## 配置模型设计

建议把远端配置扩展为：

```toml
[remote]
drive_id = ""
doclib_name = ""
root_path = "/team/docs"
```

语义：

- `drive_id`
  - 运行态主字段
  - 一旦确定，应优先使用

- `doclib_name`
  - 发现态辅助字段
  - 用于名称解析
  - 也可作为配置可读性补充

- `root_path`
  - 文档库内部的同步目标路径
  - 与文档库发现逻辑独立

## 解析优先级设计

所有运行命令在真正发起同步前，先走统一的目标解析逻辑：

1. 如果 `remote.drive_id` 已存在
   - 直接使用

2. 如果 `remote.drive_id` 为空，但 `remote.doclib_name` 存在
   - 调用 `/v7/doclibs`
   - 按名称匹配

3. 如果唯一命中
   - 得到 `drive.id`
   - 作为当前运行的 `drive_id`

4. 如果未命中或多命中
   - 直接失败
   - 引导用户使用：
     - `doclibs list`
     - `doclibs bind`

重要约束：

- `bootstrap/once/watch` 不进行交互式提问

## CLI 设计

### 新增命令组：`doclibs`

#### `doclibs list`

用途：

- 列出当前租户下可见的团队文档库

形式：

```text
doclibs list --config <path>
```

输出建议：

- 序号
- 文档库名称
- `drive.id`
- 如有可用元信息，可附带展示

#### `doclibs resolve`

用途：

- 按名称解析文档库

形式：

```text
doclibs resolve --config <path> --name <doclib_name>
doclibs resolve --config <path> --name <doclib_name> --write-config
```

行为：

- 唯一命中：输出 `drive_id`
- 加 `--write-config` 时写回配置
- 多命中：列出候选并失败
- 未命中：给出提示并失败

#### `doclibs bind`

用途：

- 交互式绑定文档库

形式：

```text
doclibs bind --config <path>
```

行为：

- 列出文档库
- 用户输入序号
- 把 `drive_id` 写回配置
- 如缺少 `doclib_name`，可顺便写回名称

## 配置写回策略

### `doclibs bind`

- 一定写回配置
- 更新：
  - `remote.drive_id`
  - 如为空则补 `remote.doclib_name`
- 不修改 `root_path`

### `doclibs resolve`

- 默认只输出解析结果
- 显式加 `--write-config` 时才写回配置

这样可以避免：

- 普通命令偷偷修改用户配置
- 脚本运行时产生难以追踪的副作用

## 错误处理设计

### 1. 文档库列表接口失败

可能原因：

- token 无效
- 权限不足
- 网络错误
- 接口不可用

要求：

- 明确显示失败类别
- 不输出含糊不清的“获取失败”

### 2. `doclib_name` 未命中

要求：

- 失败退出
- 提示用户执行 `doclibs list`

### 3. `doclib_name` 多命中

要求：

- 不自动猜
- 输出候选项
- 提示使用 `doclibs bind`

### 4. 配置缺少目标文档库信息

要求：

- 如果没有 `drive_id`
- 且没有 `doclib_name`
- 则运行命令直接失败

提示建议：

- “请先配置 `remote.drive_id`，或使用 `doclibs bind` 绑定目标文档库”

## 模块划分设计

### `client.py`

新增职责：

- `list_doclibs()`

职责边界：

- 只负责远端 API 调用
- 不负责匹配策略
- 不负责配置写回

### 新增 `resolver.py`

建议新增统一解析层，负责：

- 读取 `doclibs`
- 按名称匹配
- 处理：
  - 0 命中
  - 1 命中
  - 多命中
- 提供统一方法给 CLI 和运行命令调用

### `config.py`

新增职责：

- 支持 `remote.doclib_name`
- 提供配置回写能力

### `cli.py`

新增职责：

- `doclibs list`
- `doclibs resolve`
- `doclibs bind`
- 在 `bootstrap/once/watch` 入口前接入统一解析逻辑

## 测试设计

建议至少覆盖以下测试：

### client 层

- `GET /v7/doclibs` 请求正确
- query、认证头、签名头正确

### resolver 层

- 0 命中
- 1 命中
- 多命中

### config 层

- 回写 `drive_id`
- 回写 `doclib_name`
- 保留其他配置不变

### CLI 层

- `doclibs list`
- `doclibs resolve`
- `doclibs bind`
- `bootstrap/once/watch` 在：
  - 已有 `drive_id`
  - 仅有 `doclib_name`
  - 两者都没有
  这三种场景下的行为

## 推荐实施顺序

1. `client.list_doclibs()`
2. `resolver.py`
3. `config.py` 支持 `doclib_name` 和写回
4. `doclibs list/resolve`
5. `doclibs bind`
6. `bootstrap/once/watch` 接入统一解析
7. 更新 README 与用户文档

## 最终结论

本设计正式采用：

- 混合式发现路径
- 运行期 `drive_id` 固化
- 发现阶段可交互
- 运行阶段禁止交互

一句话概括：

> 目标文档库可以通过名称或交互发现，但一旦进入同步主流程，必须先解析并固化为 `drive_id`。
