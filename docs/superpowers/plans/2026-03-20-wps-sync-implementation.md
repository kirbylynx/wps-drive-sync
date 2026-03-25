# WPS 云文档同步接口 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个可运行在 Windows/Linux 的 Python 同步器，将一个或多个本地目录的文件变更单向同步到 WPS 云文档，并支持删除进入 WPS 官方回收站。

**Architecture:** 采用 `watchdog + 周期性 reconcile` 的混合模式。`watchdog` 只负责快速感知本地变更，真正的同步决策由 `SyncPlanner` 基于本地快照、SQLite 状态库和远端索引统一生成，避免重复事件、漏事件和原子替换带来的不一致。WPS 接入使用企业自建应用授权获取租户级 `access_token`，并按配置启用 KSO-1 签名；本地删除默认映射为 WPS 文件删除接口，使文件进入一级回收站，回收站查询和恢复由专门管理命令处理。

**Tech Stack:** Python 3.12, `httpx`, `watchdog`, `sqlite3`, `tomllib`, `pytest`

---

## Scope Corrections

- 删除策略从 `recycle_folder` 改为 `recycle_bin`。
- 不再创建 `__local_sync_recycle__` 远端目录。
- 保留 `__local_sync_conflicts__` 目录，用于双端同时修改时上传冲突副本。
- 同步器默认只执行“删除到一级回收站”，不自动做二级删除或永久删除。
- 回收站管理通过独立 API 完成，需要额外权限：
  - `kso.deleted_file.read`
  - `kso.deleted_file.readwrite`

## File Map

### Existing Files

- Modify: `pyproject.toml`
- Modify: `README.md`
- Modify: `src/wps_drive_sync/__init__.py`
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_auth.py`
- Modify: `tests/test_state.py`
- Modify: `tests/test_planner.py`
- Modify: `tests/test_client.py`

### New Source Files

- Create: `src/wps_drive_sync/config.py`
- Create: `src/wps_drive_sync/auth.py`
- Create: `src/wps_drive_sync/state.py`
- Create: `src/wps_drive_sync/planner.py`
- Create: `src/wps_drive_sync/client.py`
- Create: `src/wps_drive_sync/models.py`
- Create: `src/wps_drive_sync/sync_engine.py`
- Create: `src/wps_drive_sync/watch_service.py`
- Create: `src/wps_drive_sync/bootstrap.py`

### New Test Files

- Create: `tests/test_sync_engine.py`
- Create: `tests/test_watch_service.py`
- Create: `tests/test_cli.py`

### Responsibilities

- `config.py`: 解析 TOML 配置并归一化路径、策略项和默认值。
- `auth.py`: `TokenProvider`、`KsoSigner`、认证头生成和 token 缓存刷新。
- `state.py`: SQLite 映射表、状态查询、更新和状态迁移。
- `planner.py`: 基于本地/远端/状态三方输入产出 `CREATE/UPDATE/RECYCLE/CONFLICT/SKIP`。
- `client.py`: 只封装 WPS OpenAPI，包括 drive、children、create、request_upload、commit_upload、delete、recycle-bin。
- `bootstrap.py`: 确保远端 `root_path` 和冲突目录存在。
- `sync_engine.py`: 执行单次 reconcile，协调 planner、client 和 state。
- `watch_service.py`: `watchdog` 事件聚合、去抖、定时兜底同步。
- `cli.py`: 暴露 `bootstrap`、`once`、`watch`、`recycle` 命令。

## Configuration Contract

目标配置文件使用 TOML，首版结构如下：

```toml
[auth]
app_id = "your-app-id"
app_key = "your-app-key"
enable_kso_sign = true

[remote]
drive_id = "drive-id"
root_path = "/team/docs"

[sync]
delete_policy = "recycle_bin"
conflict_policy = "keep_both"
reconcile_interval = 300
hash_algo = "sha256"
state_db_path = ".wps-drive-sync/state.db"

[watch]
paths = ["./data", "./reports"]
recursive = true
debounce_seconds = 2.0
```

状态表首版至少包含以下列：

- `local_path`
- `drive_id`
- `file_id`
- `parent_id`
- `remote_name`
- `local_size`
- `local_mtime_ns`
- `local_sha256`
- `remote_version`
- `remote_mtime`
- `last_sync_at`
- `status`

## Remote API Contract

### Required Endpoints

- `POST https://openapi.wps.cn/oauth2/token`
- `GET /v7/drives`
- `POST /v7/drives/create`
- `GET /v7/drives/{drive_id}/files/{parent_id}/children`
- `POST /v7/drives/{drive_id}/files/{parent_id}/create`
- `POST /v7/drives/{drive_id}/files/{parent_id}/request_upload`
- `PUT {store_request.url}`
- `POST /v7/drives/{drive_id}/files/{parent_id}/commit_upload`
- `POST /v7/drives/{drive_id}/files/{file_id}/delete`
- `GET /v7/deleted_files`
- `POST /v7/deleted_files/{file_id}/restore`
- `POST /v7/deleted_files/{file_id}/delete`
- `POST /v7/deleted_files/batch_delete`
- `POST /v7/second_deleted_files/{file_id}/delete`

### Remote Semantics

- 新文件：`request_upload -> PUT store_request.url -> commit_upload`
- 已映射文件更新：如果接口支持基于 `file_id` 更新，则走更新上传；否则退化为创建新版本并刷新状态映射
- 本地删除：调用远端删除接口，将文件送入一级回收站
- 冲突：将本地版本上传到 `__local_sync_conflicts__/<原文件名>.<timestamp>.conflict`
- 启动自检：验证 token 获取、drive 可访问、`root_path` 可创建/可列出

## Task Breakdown

### Task 1: 固化配置模型与默认值

**Files:**
- Create: `src/wps_drive_sync/config.py`
- Modify: `tests/test_config.py`
- Test: `tests/test_config.py`

- [ ] **Step 1: 写失败测试，覆盖 TOML 解析和 `root_path` 归一化**

```python
def test_load_config_parses_toml_sections(tmp_path):
    config = load_config(tmp_path / "config.toml")
    assert config.remote.root_path == "team/docs"
    assert config.sync.delete_policy == "recycle_bin"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_config.py -q`
Expected: FAIL with `ModuleNotFoundError` or missing attribute errors

- [ ] **Step 3: 实现最小配置模型**

```python
@dataclass(slots=True)
class SyncConfig:
    delete_policy: str = "recycle_bin"
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_config.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_config.py src/wps_drive_sync/config.py && git commit -m "feat: add config loading"`

### Task 2: 实现认证与 KSO-1 签名

**Files:**
- Create: `src/wps_drive_sync/auth.py`
- Modify: `tests/test_auth.py`
- Test: `tests/test_auth.py`

- [ ] **Step 1: 写失败测试，覆盖缓存命中、过期刷新和 KSO-1 签名**

```python
def test_token_provider_caches_unexpired_token():
    provider = TokenProvider(...)
    assert provider.get_token() == "token-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_auth.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现 `TokenResponse`、`TokenProvider` 和 `KsoSigner`**

```python
class TokenProvider:
    def get_token(self) -> str:
        ...
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_auth.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_auth.py src/wps_drive_sync/auth.py && git commit -m "feat: add auth and kso signer"`

### Task 3: 封装 WPS API Client 与回收站接口

**Files:**
- Create: `src/wps_drive_sync/client.py`
- Create: `src/wps_drive_sync/models.py`
- Modify: `tests/test_client.py`
- Test: `tests/test_client.py`

- [ ] **Step 1: 写失败测试，覆盖新建上传、删除到回收站、一级回收站查询和恢复**

```python
def test_upload_new_file_uses_request_put_commit():
    result = client.upload_new_file(...)
    assert result["id"] == "file-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_client.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现 `WpsClient` 最小封装**

```python
class WpsClient:
    def upload_new_file(self, ...):
        ...

    def delete_file(self, drive_id: str, file_id: str):
        ...

    def list_deleted_files(self, drive_id: str):
        ...
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_client.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_client.py src/wps_drive_sync/client.py src/wps_drive_sync/models.py && git commit -m "feat: add wps api client"`

### Task 4: 实现本地状态库

**Files:**
- Create: `src/wps_drive_sync/state.py`
- Modify: `tests/test_state.py`
- Test: `tests/test_state.py`

- [ ] **Step 1: 写失败测试，覆盖建表、插入、更新和列表查询**

```python
def test_state_store_persists_and_loads_records(tmp_path):
    store = StateStore(tmp_path / "state.db")
    store.upsert(record)
    assert store.get(record.local_path) == record
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_state.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现 SQLite 状态存储**

```python
CREATE TABLE IF NOT EXISTS sync_state (...);
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_state.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_state.py src/wps_drive_sync/state.py && git commit -m "feat: add sqlite sync state store"`

### Task 5: 实现同步规划器

**Files:**
- Create: `src/wps_drive_sync/planner.py`
- Modify: `tests/test_planner.py`
- Test: `tests/test_planner.py`

- [ ] **Step 1: 写失败测试，覆盖 `CREATE/UPDATE/RECYCLE/CONFLICT/SKIP`**

```python
def test_plan_marks_conflict_when_both_local_and_remote_changed():
    plan = planner.plan(...)
    assert plan[0].action_type is PlannedActionType.CONFLICT
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_planner.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现 `SyncPlanner` 和数据模型**

```python
class PlannedActionType(Enum):
    CREATE = "create"
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_planner.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_planner.py src/wps_drive_sync/planner.py && git commit -m "feat: add sync planner"`

### Task 6: 实现远端目录 bootstrap 与单次 reconcile

**Files:**
- Create: `src/wps_drive_sync/bootstrap.py`
- Create: `src/wps_drive_sync/sync_engine.py`
- Create: `tests/test_sync_engine.py`
- Test: `tests/test_sync_engine.py`

- [ ] **Step 1: 写失败测试，覆盖多级目录创建、冲突目录创建和单次同步**

```python
def test_sync_once_creates_missing_remote_folder_and_uploads_new_file():
    result = sync_once(...)
    assert result.created == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_sync_engine.py -q`
Expected: FAIL with missing module or missing behavior errors

- [ ] **Step 3: 实现 `bootstrap_remote_tree()` 和 `sync_once()`**

```python
def sync_once(config: AppConfig, client: WpsClient, store: StateStore) -> SyncRunResult:
    ...
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_sync_engine.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_sync_engine.py src/wps_drive_sync/bootstrap.py src/wps_drive_sync/sync_engine.py && git commit -m "feat: add bootstrap and sync engine"`

### Task 7: 实现 watch 模式与周期性 reconcile

**Files:**
- Create: `src/wps_drive_sync/watch_service.py`
- Create: `tests/test_watch_service.py`
- Test: `tests/test_watch_service.py`

- [ ] **Step 1: 写失败测试，覆盖事件聚合、去抖和周期性兜底**

```python
def test_watch_service_debounces_burst_events():
    service = WatchService(...)
    assert service.pending_count == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_watch_service.py -q`
Expected: FAIL with missing module or missing behavior errors

- [ ] **Step 3: 实现 `WatchService`**

```python
class WatchService:
    def run_forever(self) -> None:
        ...
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_watch_service.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_watch_service.py src/wps_drive_sync/watch_service.py && git commit -m "feat: add watch service"`

### Task 8: 提供 CLI 与操作文档

**Files:**
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `src/wps_drive_sync/__init__.py`
- Modify: `README.md`
- Modify: `pyproject.toml`
- Create: `tests/test_cli.py`
- Test: `tests/test_cli.py`

- [ ] **Step 1: 写失败测试，覆盖 `bootstrap`、`once`、`watch`、`recycle list`、`recycle restore`**

```python
def test_cli_bootstrap_command_runs_successfully():
    result = runner.invoke(app, ["bootstrap", "--config", "config.toml"])
    assert result.exit_code == 0
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py -q`
Expected: FAIL with missing command or exit code mismatch

- [ ] **Step 3: 实现 CLI 和使用文档**

```python
def main() -> int:
    ...
```

- [ ] **Step 4: 运行测试确认通过**

Run: `python -m pytest tests/test_cli.py -q`
Expected: PASS

- [ ] **Step 5: 如果仓库已初始化 git，则提交这一小步**

Run: `git add tests/test_cli.py src/wps_drive_sync/cli.py README.md pyproject.toml && git commit -m "feat: add sync cli"`

## Integration Verification

- [ ] 运行核心单测：
  - `python -m pytest tests/test_config.py tests/test_auth.py tests/test_state.py tests/test_planner.py tests/test_client.py -q`
- [ ] 运行集成层单测：
  - `python -m pytest tests/test_sync_engine.py tests/test_watch_service.py tests/test_cli.py -q`
- [ ] 运行全量测试：
  - `python -m pytest -q`
- [ ] 手工验证最小流程：
  - 准备一个测试目录和一个小文件
  - 执行 `python -m wps_drive_sync.cli bootstrap --config config.toml`
  - 执行 `python -m wps_drive_sync.cli once --config config.toml`
  - 确认远端出现文件
  - 删除本地文件后再次执行 `once`
  - 确认远端文件进入一级回收站而不是直接永久删除
  - 执行 `python -m wps_drive_sync.cli recycle list --config config.toml`
  - 确认能列出回收站文件

## Open Questions To Resolve During Implementation

- `request_upload(file_id=...)` 的更新模式字段是否与当前开放接口完全一致；若文档实际要求不同，请以官方接口字段为准并补测试。
- `commit_upload` 的响应是否稳定返回版本信息；如果没有，状态库应兼容空版本。
- 远端目录创建接口是否允许直接使用路径级参数创建多级目录；若不允许，则需要逐级确保目录存在。
- 回收站接口是否需要与普通删除接口分离权限配置；如果租户权限不足，CLI 需要给出明确错误提示。

## Non-Goals For Phase 1

- 不做双向同步
- 不消费 WPS 端 webhook / 回调
- 不实现分块上传
- 不自动清空二级回收站
- 不做按团队名或文档库名自动发现 drive

## Execution Notes

- 所有实现按 TDD 执行，先写测试，再写最小代码，再补重构。
- `watchdog` 只负责触发，不直接决定同步动作。
- 任何删除行为都必须保持幂等；目标不存在时应安全返回。
- 遇到 401/403/429/5xx 时，优先实现统一错误模型和有限重试，而不是在调用点散落重试逻辑。
