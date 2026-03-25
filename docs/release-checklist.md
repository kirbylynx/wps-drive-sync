# 发布清单

本文档用于执行 `wps-drive-sync` 的手工发布前检查。

## 1. 发版前检查

- 确认版本号已更新到预期值
- 确认 `README.md`、`docs/user-guide.md`、`CHANGELOG.md` 已同步
- 确认 `LICENSE` 存在且为 MIT
- 确认示例配置不包含真实 `app_id`、`app_key`、`drive_id`
- 确认仓库中没有本机绝对路径、测试租户信息、临时图片、状态库、缓存目录
- 确认项目名、包名、CLI 名都已统一为：
  - `wps-drive-sync`
  - `wps_drive_sync`

## 2. 回归验证

执行：

```powershell
python -m pytest -q
python .\run_sync.py --help
python .\run_sync.py auth --help
python .\run_sync.py doclibs --help
```

预期：

- 测试全部通过
- CLI 帮助输出中的程序名显示为 `wps-drive-sync`

## 3. 发布产物检查

- `pyproject.toml`
  - `name = "wps-drive-sync"`
  - `version` 为目标版本
  - `license = {text = "MIT"}`
- `src/wps_drive_sync`
  - 包目录存在
- `run_sync.py`
  - 本地入口可正常导入 `wps_drive_sync.cli`

## 4. 建议打包验证

如需在正式发布前做本地打包验证，可执行：

```powershell
python -m pip install -U build
python -m build
```

然后检查：

- `dist/` 目录成功生成源码包和 wheel
- 新建虚拟环境里可安装
- `wps-drive-sync --help` 可运行

## 5. Git 发布建议

建议发布时至少完成：

- 合并最终发布分支
- 打版本标签，例如 `v0.1.0`
- 在代码托管平台发布 Release，并附带：
  - 版本说明
  - 主要能力
  - 已知限制

## 6. 发布后抽查

- 用一份新的本地配置复制自 `docs/examples/config.example.toml`
- 执行一次：

```powershell
python .\run_sync.py doctor --config .\config.toml
```

- 确认新用户按 README 可以走通：
  - `auth login`
  - `doclibs bind`
  - `bootstrap`
  - `once`
