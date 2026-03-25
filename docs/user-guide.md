# WPS云文档同步工具使用说明

本文档是面向最终使用者的操作手册，重点关注实际使用顺序、配置含义和常见排障方法。

如果你是第一次接入，建议先阅读根目录的 [README](../README.md)。

## 1. 推荐使用路径

当前版本推荐这条主路径：

1. 创建 WPS 企业自建应用
2. 配置用户授权回调地址
3. 填写本地配置文件
4. 执行 `auth login`
5. 执行 `doclibs bind`
6. 执行 `doctor`
7. 执行 `bootstrap`
8. 执行 `once`
9. 最后执行 `watch`

当前不推荐把“应用写盘授权”当作同步主路径的必经步骤。

## 2. 建议权限

建议至少配置：

- `kso.drive.readwrite`
- `kso.file.readwrite`
- `kso.file_permission.readwrite`
- `kso.doclib.read`

如果你还需要回收站命令，建议补齐：

- `kso.deleted_file.read`
- `kso.deleted_file.readwrite`

## 3. 回调地址

默认本地回调地址是：

```text
http://127.0.0.1:17935/callback
```

如果你修改了：

- `[auth].redirect_host`
- `[auth].redirect_port`

就需要在 WPS 开发者后台同步修改用户授权回调地址。

## 4. 配置文件

参考 [docs/examples/config.example.toml](examples/config.example.toml)。

建议第一次使用时：

- `remote.drive_id = ""`
- `remote.doclib_name = ""`
- `remote.root_path = "/team/docs/local-sync"`
- `sync.auth_mode = "user"`

这样可以先通过 `doclibs bind` 自动写回目标盘，再把同步内容放在文档库子目录中。

## 5. 常用命令说明

### 5.1 登录与授权

```powershell
python .\run_sync.py auth login --config .\config.toml
python .\run_sync.py auth status --config .\config.toml
python .\run_sync.py auth logout --config .\config.toml
```

### 5.2 文档库发现

```powershell
python .\run_sync.py doclibs list --config .\config.toml
python .\run_sync.py doclibs bind --config .\config.toml
python .\run_sync.py doclibs resolve --config .\config.toml --name "目标文档库" --write-config
```

### 5.3 同步命令

```powershell
python .\run_sync.py bootstrap --config .\config.toml
python .\run_sync.py once --config .\config.toml
python .\run_sync.py watch --config .\config.toml
```

### 5.4 自检与状态查看

```powershell
python .\run_sync.py doctor --config .\config.toml
python .\run_sync.py sync status --config .\config.toml
```

### 5.5 回收站命令

```powershell
python .\run_sync.py recycle list --config .\config.toml
python .\run_sync.py recycle restore --config .\config.toml <file_id>
python .\run_sync.py recycle purge --config .\config.toml --target second <file_id>
python .\run_sync.py recycle purge --config .\config.toml --target permanent <file_id>
```

## 6. 多目录同步规则

单目录时：

- 本地相对路径原样映射到远端

多目录时：

- 自动使用监听目录名作为远端前缀

例如：

- `alpha/report.txt -> alpha/report.txt`
- `beta/report.txt -> beta/report.txt`

如果两个监听目录都叫 `shared`，程序会直接失败，不会尝试自动猜测。

## 7. `watch.log_level`

支持：

- `quiet`
- `summary`
- `standard`
- `verbose`

含义分别是：

- `quiet`：只保留异常
- `summary`：只打印同步结果摘要
- `standard`：打印摘要和关键路径
- `verbose`：额外打印 watcher 事件和触发原因

正常日志统一带本地毫秒时间戳，格式为：

```text
YYYY-MM-DD HH:MM:SS.mmm
```

## 8. 安全建议

- 第一次联调时不要把 `root_path` 指向文档库根目录
- 建议先使用独立测试子目录
- 建议先用 `once` 验证，再使用 `watch`
- 不要把真实 `app_id/app_key` 提交到仓库
- 本地配置文件建议自己另存为 `config.toml`，不要直接改示例文件

## 9. 常见问题

### 9.1 `doclibs list` 为空

通常优先检查：

- 是否已登录
- 当前登录用户是否可见目标文档库
- `kso.doclib.read` 是否在当前授权 token 中生效

### 9.2 `doctor` 失败

优先看：

- `watch.paths` 是否存在
- `drive_id` 是否为空
- 用户登录态是否失效
- `doclibs_access` 是否报 scope 或 401 错误

### 9.3 想清空登录态重新授权

```powershell
python .\run_sync.py auth logout --config .\config.toml
python .\run_sync.py auth login --config .\config.toml
```

### 9.4 删除后为什么没有直接从云端消失

这是当前设计语义：

- 本地删除默认进入 WPS 一级回收站
- 不是直接永久删除

## 10. 参考资料

- [WPS OpenAPI 文档索引](reference/wps-openapi-doc-index.md)
- [WPS 接口速查表](reference/wps-openapi-quick-reference.md)
- [用户授权与盘授权备忘](reference/wps-user-auth-drive-grant-notes.md)
