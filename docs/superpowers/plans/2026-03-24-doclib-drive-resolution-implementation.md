# 文档库发现与 Drive 解析实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为项目增加团队文档库发现与 `drive_id` 解析能力，让用户在不知道 `drive_id` 的情况下也能定位到目标 WPS 文档库，同时保持同步命令无交互、可自动化运行。

**Architecture:** 继续把 WPS OpenAPI 调用收敛在 `client.py`，新增专门的 `resolver.py` 负责 `doclib_name -> drive_id` 的匹配与解析，把 `config.py` 扩展为支持 `doclib_name` 和安全写回配置。`doclibs` 命令组负责发现、解析和交互式绑定；`bootstrap/once/watch` 在执行前统一走“非交互解析目标 drive”流程，解析失败时给出明确下一步提示。

**Tech Stack:** Python 3.12, `httpx`, `watchdog`, `tomllib`, `sqlite3`, `pytest`, `argparse`

---

## 范围确认

本计划只覆盖一个清晰子系统：团队文档库发现与 `drive_id` 解析。它不会改变现有同步语义、状态库存储格式、watcher 架构和冲突策略。

## 文件规划

### 现有文件

- Modify: `src/wps_drive_sync/client.py`
- Modify: `src/wps_drive_sync/config.py`
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `src/wps_drive_sync/bootstrap.py`
- Modify: `src/wps_drive_sync/sync_engine.py`
- Modify: `tests/test_client.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_cli.py`
- Modify: `tests/test_sync_engine.py`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/user-guide.md`
- Modify: `docs/examples/config.example.toml`
- Modify: `docs/reference/wps-openapi-doc-index.md`
- Modify: `docs/reference/wps-openapi-quick-reference.md`

### 新增文件

- Create: `src/wps_drive_sync/resolver.py`
- Create: `tests/test_resolver.py`

### 职责划分

- `client.py`
  - 新增 `/v7/doclibs` 调用
  - 规范化文档库响应结构
- `resolver.py`
  - 封装目标 drive 解析和名称匹配规则
- `config.py`
  - 支持 `remote.doclib_name`
  - 提供配置写回能力
- `cli.py`
  - 新增 `doclibs list/resolve/bind`
  - 在 `bootstrap/once/watch` 前统一解析目标 drive
- `bootstrap.py` / `sync_engine.py`
  - 消费解析后的 `drive_id`
- 文档
  - 说明发现式配置流程
  - 保留高级用户直接配置 `drive_id` 的路径

## 已锁定的设计规则

- `drive_id` 仍然是运行态主键
- `doclib_name` 只是发现阶段的辅助字段，不是同步主键
- `bootstrap`、`once`、`watch` 必须保持无交互
- 只有 `doclibs bind` 允许交互式让用户选择文档库
- 名称冲突时必须显式失败，不能自动猜测

## 任务拆解

### Task 1: 为 WPS Client 增加文档库列表能力

**Files:**
- Modify: `src/wps_drive_sync/client.py`
- Modify: `tests/test_client.py`
- Test: `tests/test_client.py`

- [ ] **Step 1: 先写失败测试，覆盖文档库列表获取**

```python
def test_list_doclibs_calls_v7_doclibs_and_normalizes_drive_id():
    doclibs = client.list_doclibs()
    assert doclibs[0]["drive_id"] == "drive-1"
```

- [ ] **Step 2: 运行测试确认它先失败**

Run: `python -m pytest tests/test_client.py::test_list_doclibs_calls_v7_doclibs_and_normalizes_drive_id -q`
Expected: FAIL with missing `list_doclibs` or response-shape mismatch

- [ ] **Step 3: 实现最小 client 支持**

```python
def list_doclibs(self) -> list[dict[str, Any]]:
    data = self._request_json("GET", "/v7/doclibs")
    return [...]
```

- [ ] **Step 4: 增加 401 后刷新 token 再重试的回归测试**

```python
def test_list_doclibs_retries_once_after_401():
    assert provider.calls == [False, True]
```

- [ ] **Step 5: 运行 client 侧测试**

Run: `python -m pytest tests/test_client.py -q`
Expected: PASS

- [ ] **Step 6: 如果 git 已初始化，则提交这一小步**

```bash
git add tests/test_client.py src/wps_drive_sync/client.py
git commit -m "feat: add doclib list client support"
```

### Task 2: 增加 `doclib_name -> drive_id` 解析器

**Files:**
- Create: `src/wps_drive_sync/resolver.py`
- Create: `tests/test_resolver.py`
- Test: `tests/test_resolver.py`

- [ ] **Step 1: 先写失败测试，覆盖 0 命中 / 1 命中 / 多命中**

```python
def test_resolve_drive_id_returns_unique_drive_id():
    result = resolve_drive_id(...)
    assert result.drive_id == "drive-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_resolver.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现最小解析模型与匹配规则**

```python
@dataclass(slots=True)
class ResolutionResult:
    drive_id: str
    doclib_name: str
```

- [ ] **Step 4: 为“未找到”和“重名冲突”增加明确异常**

```python
class DoclibNotFoundError(Exception): ...
class DoclibAmbiguousError(Exception): ...
```

- [ ] **Step 5: 运行 resolver 测试**

Run: `python -m pytest tests/test_resolver.py -q`
Expected: PASS

- [ ] **Step 6: 如果 git 已初始化，则提交这一小步**

```bash
git add tests/test_resolver.py src/wps_drive_sync/resolver.py
git commit -m "feat: add doclib drive resolver"
```

### Task 3: 扩展配置模型并增加安全写回

**Files:**
- Modify: `src/wps_drive_sync/config.py`
- Modify: `tests/test_config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: 先写失败测试，覆盖 `remote.doclib_name` 解析和配置写回**

```python
def test_load_config_reads_remote_doclib_name():
    assert config.remote.doclib_name == "Finance"

def test_update_remote_config_writes_drive_id_without_losing_root_path():
    updated = load_config(path)
    assert updated.remote.drive_id == "group-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_config.py -q`
Expected: FAIL with missing field or missing write-back helper

- [ ] **Step 3: 实现最小配置改动**

```python
@dataclass(slots=True)
class RemoteConfig:
    drive_id: str
    doclib_name: str
    root_path: str
```

- [ ] **Step 4: 实现只改 `[remote]` 的配置写回函数**

```python
def update_remote_config(path: str | Path, *, drive_id: str, doclib_name: str | None) -> None:
    ...
```

- [ ] **Step 5: 运行 config 测试**

Run: `python -m pytest tests/test_config.py -q`
Expected: PASS

- [ ] **Step 6: 如果 git 已初始化，则提交这一小步**

```bash
git add tests/test_config.py src/wps_drive_sync/config.py
git commit -m "feat: support doclib config resolution fields"
```

### Task 4: 增加 `doclibs` CLI 命令组

**Files:**
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `tests/test_cli.py`
- Modify: `src/wps_drive_sync/config.py`
- Modify: `src/wps_drive_sync/client.py`
- Modify: `src/wps_drive_sync/resolver.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: 先写失败测试，覆盖 `doclibs list`、`resolve`、`bind`**

```python
def test_doclibs_list_prints_available_doclibs():
    exit_code = cli.main(["doclibs", "list", "--config", "config.toml"])
    assert "Finance" in output
```

- [ ] **Step 2: 增加一个失败测试，覆盖交互式 `bind`**

```python
def test_doclibs_bind_writes_selected_drive_id(monkeypatch):
    monkeypatch.setattr("builtins.input", lambda _: "2")
```

- [ ] **Step 3: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py -q`
Expected: FAIL with missing parser branch or missing command handler

- [ ] **Step 4: 实现最小 `doclibs` 命令处理**

```python
doclibs list
doclibs resolve --name ...
doclibs bind
```

- [ ] **Step 5: 给 `resolve` 增加 `--write-config`**

```python
if args.write_config:
    update_remote_config(...)
```

- [ ] **Step 6: 运行 CLI 测试**

Run: `python -m pytest tests/test_cli.py -q`
Expected: PASS

- [ ] **Step 7: 如果 git 已初始化，则提交这一小步**

```bash
git add tests/test_cli.py src/wps_drive_sync/cli.py src/wps_drive_sync/config.py src/wps_drive_sync/resolver.py
git commit -m "feat: add doclib discovery commands"
```

### Task 5: 在同步命令前统一解析目标 Drive

**Files:**
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `src/wps_drive_sync/bootstrap.py`
- Modify: `src/wps_drive_sync/sync_engine.py`
- Modify: `tests/test_cli.py`
- Modify: `tests/test_sync_engine.py`
- Modify: `tests/test_resolver.py`
- Test: `tests/test_cli.py`
- Test: `tests/test_sync_engine.py`

- [ ] **Step 1: 先写失败测试，覆盖 `bootstrap/once/watch` 前的非交互解析**

```python
def test_once_command_resolves_drive_id_from_doclib_name():
    assert resolved_config.remote.drive_id == "group-1"
```

- [ ] **Step 2: 增加一个失败测试，覆盖“既没有 `drive_id` 也没有 `doclib_name`”**

```python
def test_bootstrap_fails_with_actionable_message_when_no_target_is_configured():
    assert exit_code == 1
```

- [ ] **Step 3: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py tests/test_sync_engine.py tests/test_resolver.py -q`
Expected: FAIL with missing resolution path

- [ ] **Step 4: 实现共享的运行期目标解析**

```python
def _resolve_runtime_config(config: AppConfig, client: WpsClient) -> AppConfig:
    ...
```

- [ ] **Step 5: 确保 `bootstrap/once/watch` 永远不弹交互**

```python
raise SystemExit(1)
```

- [ ] **Step 6: 运行目标测试**

Run: `python -m pytest tests/test_cli.py tests/test_sync_engine.py tests/test_resolver.py -q`
Expected: PASS

- [ ] **Step 7: 如果 git 已初始化，则提交这一小步**

```bash
git add tests/test_cli.py tests/test_sync_engine.py tests/test_resolver.py src/wps_drive_sync/cli.py src/wps_drive_sync/bootstrap.py src/wps_drive_sync/sync_engine.py src/wps_drive_sync/resolver.py
git commit -m "feat: resolve drive id before sync commands"
```

### Task 6: 更新文档与示例配置

**Files:**
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/user-guide.md`
- Modify: `docs/examples/config.example.toml`
- Modify: `docs/reference/wps-openapi-doc-index.md`
- Modify: `docs/reference/wps-openapi-quick-reference.md`
- Test: none (manual verification)

- [ ] **Step 1: 更新示例配置，展示 `doclib_name` 和 `drive_id` 的优先级**

```toml
[remote]
drive_id = ""
doclib_name = "Finance"
```

- [ ] **Step 2: 更新 README 快速开始，优先推荐首次使用走 `doclibs bind`**

```text
python .\run_sync.py doclibs bind --config .\config.toml
```

- [ ] **Step 3: 更新用户文档，覆盖三种目标选择路径**

```text
直接 drive_id / 按名称解析 / 交互式绑定
```

- [ ] **Step 4: 更新 WPS 参考文档，把 `/v7/doclibs` 纳入索引**

```text
GET /v7/doclibs
```

- [ ] **Step 5: 手工复核文档**

Check:
- 命令名与 CLI 一致
- 配置示例与解析器一致
- 文档明确说明同步命令无交互

- [ ] **Step 6: 如果 git 已初始化，则提交这一小步**

```bash
git add README.md AGENTS.md docs/user-guide.md docs/examples/config.example.toml docs/reference/wps-openapi-doc-index.md docs/reference/wps-openapi-quick-reference.md
git commit -m "docs: add doclib discovery workflow"
```

## 集成验证

- [ ] 运行 resolver 与 CLI 测试：
  - `python -m pytest tests/test_resolver.py tests/test_cli.py -q`
- [ ] 运行 config 与 client 测试：
  - `python -m pytest tests/test_config.py tests/test_client.py -q`
- [ ] 运行 sync 相关测试：
  - `python -m pytest tests/test_sync_engine.py -q`
- [ ] 运行全量测试：
  - `python -m pytest -q`
- [ ] 冒烟验证帮助输出：
  - `python .\run_sync.py --help`
  - `python .\run_sync.py doclibs --help`
- [ ] 手工验证首次配置链路：
  - 准备一个只含 `app_id/app_key/root_path` 的配置
  - 执行 `python .\run_sync.py doclibs bind --config .\config.toml`
  - 确认 `remote.drive_id` 被写回
  - 执行 `python .\run_sync.py bootstrap --config .\config.toml`
  - 确认目标文档库内部路径可访问

## 实现时需要再次核对的问题

- 确认 `GET /v7/doclibs` 的真实返回结构，重点核对：
  - 顶层列表字段名
  - `drive.id`
  - 文档库显示名称字段
- 确认 `doclibs` 能力是否需要额外权限范围
- 确认名称匹配应使用精确匹配、大小写不敏感还是 trim 后精确匹配；默认实现应先使用精确字符串匹配，除非官方字段或真实返回要求不同

## 本计划不做的事情

- 不围绕 doclib 重构同步状态库
- 不做模糊匹配或“最像的候选自动选择”
- 不自动创建 doclib
- 不让 `watch` 进入交互式模式
- 不移除现有直接配置 `drive_id` 的路径
