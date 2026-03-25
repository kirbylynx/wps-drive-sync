# 用户授权与盘授权实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为项目补齐“用户授权 + 盘开启分享 + 盘授权给应用”的配置链路，让用户能在第一次配置时完成授权、选盘、授权目标盘，并在之后使用无交互命令持续同步。

**Architecture:** 保留现有租户级应用授权能力，在此基础上新增用户授权层、本地授权状态存储层和盘授权层。`doclibs` 命令从“应用直接列盘”改为“依赖用户授权列盘”；`drive grant` 负责串起 `/v7/service_principals/current`、`/v7/drives/{drive_id}/open_link`、`/v7/drives/{drive_id}/permissions/batch_create`；`bootstrap/once/watch` 在启动前统一校验 `drive_id`、用户授权态和盘授权态，确保运行阶段完全无交互。

**Tech Stack:** Python 3.12, `httpx`, `argparse`, `sqlite3`, `watchdog`, `pytest`, 本地临时 HTTP 回调服务

---

## 范围确认

本计划只覆盖一个清晰子系统：

- 用户授权
- 盘开启分享
- 目标盘授权
- 基于用户可见范围的文档库发现

本计划不覆盖：

- 双向同步
- WPS 回调消费
- 前端 GUI

## 文件规划

### 现有文件

- Modify: `src/wps_drive_sync/auth.py`
- Modify: `src/wps_drive_sync/client.py`
- Modify: `src/wps_drive_sync/config.py`
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `src/wps_drive_sync/resolver.py`
- Modify: `src/wps_drive_sync/state.py`
- Modify: `tests/test_auth.py`
- Modify: `tests/test_client.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_cli.py`
- Modify: `tests/test_resolver.py`
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/user-guide.md`
- Modify: `docs/examples/config.example.toml`
- Modify: `docs/reference/wps-openapi-doc-index.md`
- Modify: `docs/reference/wps-openapi-quick-reference.md`

### 新增文件

- Create: `src/wps_drive_sync/auth_store.py`
- Create: `src/wps_drive_sync/oauth_callback.py`
- Create: `src/wps_drive_sync/user_auth_service.py`
- Create: `src/wps_drive_sync/drive_grant_service.py`
- Create: `tests/test_auth_store.py`
- Create: `tests/test_oauth_callback.py`
- Create: `tests/test_user_auth_service.py`
- Create: `tests/test_drive_grant_service.py`

## 已锁定规则

- `bootstrap/once/watch` 必须保持无交互
- `remote.drive_id` 仍然是运行态主键
- 用户 token 与盘授权态不写入手工维护的 TOML
- `doclibs` 命令必须基于用户授权态工作
- 未完成盘授权时，同步命令必须明确失败
- `drive grant` 必须按固定顺序执行：
  - `service_principals/current`
  - `open_link`
  - `permissions/batch_create`

## 任务拆解

### Task 1: 先把错误前提从文档中移除

**Files:**
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/user-guide.md`
- Modify: `docs/reference/wps-openapi-doc-index.md`
- Modify: `docs/reference/wps-openapi-quick-reference.md`

- [ ] **Step 1: 更新 README，移除“应用授权即可直接列盘”的表达**
- [ ] **Step 2: 更新用户手册，改成“先用户授权，再选盘，再盘授权”**
- [ ] **Step 3: 更新 AGENTS，记录双授权模型与当前已知限制**
- [ ] **Step 4: 在参考文档中增加授权链路注意事项**
- [ ] **Step 5: 人工检查上述文档，确保不再误导首次用户**

Run: `Get-Content README.md`, `Get-Content docs/user-guide.md`
Expected: 文档明确写出“用户授权 + 盘授权”前置条件

### Task 2: 扩展配置模型，只增加必要配置项

**Files:**
- Modify: `src/wps_drive_sync/config.py`
- Modify: `docs/examples/config.example.toml`
- Modify: `tests/test_config.py`

- [ ] **Step 1: 先写失败测试，覆盖回调地址配置读取**

```python
def test_load_config_reads_auth_redirect_settings():
    assert config.auth.redirect_host == "127.0.0.1"
    assert config.auth.redirect_port == 17935
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_config.py -q`
Expected: FAIL with missing config fields

- [ ] **Step 3: 为 `AuthConfig` 增加最小字段**

```python
@dataclass(slots=True)
class AuthConfig:
    app_id: str
    app_key: str
    enable_kso_sign: bool = False
    redirect_host: str = "127.0.0.1"
    redirect_port: int = 17935
```

- [ ] **Step 4: 更新配置示例**

```toml
[auth]
redirect_host = "127.0.0.1"
redirect_port = 17935
```

- [ ] **Step 5: 运行配置测试**

Run: `python -m pytest tests/test_config.py -q`
Expected: PASS

### Task 3: 增加本地授权状态存储

**Files:**
- Create: `src/wps_drive_sync/auth_store.py`
- Modify: `src/wps_drive_sync/state.py`
- Create: `tests/test_auth_store.py`

- [ ] **Step 1: 先写失败测试，覆盖用户授权态保存与读取**

```python
def test_auth_store_saves_and_loads_user_session():
    store.save_user_session(...)
    assert store.load_user_session().refresh_token == "refresh-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_auth_store.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现最小用户授权状态模型**

```python
@dataclass(slots=True)
class UserSession:
    access_token: str
    refresh_token: str
    expires_at: int
```

- [ ] **Step 4: 实现盘授权状态模型**

```python
@dataclass(slots=True)
class DriveGrant:
    drive_id: str
    granted_at: int
```

- [ ] **Step 5: 用 SQLite 持久化两类状态**
- [ ] **Step 6: 运行授权状态测试**

Run: `python -m pytest tests/test_auth_store.py -q`
Expected: PASS

### Task 4: 增加用户授权服务

**Files:**
- Modify: `src/wps_drive_sync/auth.py`
- Create: `src/wps_drive_sync/user_auth_service.py`
- Create: `src/wps_drive_sync/oauth_callback.py`
- Modify: `tests/test_auth.py`
- Create: `tests/test_user_auth_service.py`
- Create: `tests/test_oauth_callback.py`

- [ ] **Step 1: 先写失败测试，覆盖授权 URL 构造**

```python
def test_user_auth_service_builds_authorize_url():
    assert "redirect_uri=" in url
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_user_auth_service.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 实现最小授权 URL 构造与本地回调接收**
- [ ] **Step 4: 增加 code 换 token 的 client 封装**
- [ ] **Step 5: 增加 refresh token 刷新逻辑**
- [ ] **Step 6: 运行授权服务相关测试**

Run: `python -m pytest tests/test_auth.py tests/test_user_auth_service.py tests/test_oauth_callback.py -q`
Expected: PASS

### Task 5: 增加盘授权服务

**Files:**
- Create: `src/wps_drive_sync/drive_grant_service.py`
- Modify: `src/wps_drive_sync/client.py`
- Create: `tests/test_drive_grant_service.py`
- Modify: `tests/test_client.py`

- [ ] **Step 1: 先写失败测试，覆盖“授权指定 drive 给应用”**

```python
def test_drive_grant_service_marks_drive_as_granted():
    result = service.grant_drive("drive-1")
    assert result.drive_id == "drive-1"
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_drive_grant_service.py -q`
Expected: FAIL with `ModuleNotFoundError`

- [ ] **Step 3: 在 client 层补齐以下接口封装**

```python
get_current_service_principal()
open_drive_link(drive_id=...)
batch_create_drive_permissions(drive_id=..., ...)
```

- [ ] **Step 4: 在 service 层按固定顺序封装 grant 逻辑**

```python
subject_id = client.get_current_service_principal()["id"]
client.open_drive_link(drive_id=drive_id, ...)
client.batch_create_drive_permissions(
    drive_id=drive_id,
    subjects=[{"subject_id": subject_id, ...}],
)
```
- [ ] **Step 5: 运行盘授权相关测试**

Run: `python -m pytest tests/test_drive_grant_service.py tests/test_client.py -q`
Expected: PASS

### Task 6: 重构 `doclibs` 为“用户授权后发现”

**Files:**
- Modify: `src/wps_drive_sync/client.py`
- Modify: `src/wps_drive_sync/resolver.py`
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `tests/test_client.py`
- Modify: `tests/test_resolver.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: 先写失败测试，覆盖“未授权时 doclibs list 明确失败”**

```python
def test_doclibs_list_requires_user_auth(capsys):
    assert main([...]) == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py -q`
Expected: FAIL with old behavior mismatch

- [ ] **Step 3: 把 `doclibs` 列表查询切换到 user token provider**
- [ ] **Step 4: 保持 `resolve/bind` 现有交互和解析规则，但改为依赖用户授权态**
- [ ] **Step 5: 运行 `doclibs` 相关测试**

Run: `python -m pytest tests/test_cli.py tests/test_resolver.py tests/test_client.py -q`
Expected: PASS

### Task 7: 增加 `auth` 与 `drive` CLI

**Files:**
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: 先写失败测试，覆盖 `auth login/status/logout`**

```python
def test_auth_status_prints_missing_session(capsys):
    assert "not logged in" in captured.out
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py -q`
Expected: FAIL with unknown command

- [ ] **Step 3: 增加 `auth` 命令组**
- [ ] **Step 4: 增加 `drive grant/status` 命令组**
- [ ] **Step 5: 运行 CLI 测试**

Run: `python -m pytest tests/test_cli.py -q`
Expected: PASS

### Task 8: 在同步主链路前加校验门

**Files:**
- Modify: `src/wps_drive_sync/cli.py`
- Modify: `src/wps_drive_sync/bootstrap.py`
- Modify: `src/wps_drive_sync/sync_engine.py`
- Modify: `tests/test_cli.py`

- [ ] **Step 1: 先写失败测试，覆盖未盘授权时 `once/bootstrap/watch` 失败**

```python
def test_once_fails_when_drive_not_granted():
    assert main([...]) == 1
```

- [ ] **Step 2: 运行测试确认失败**

Run: `python -m pytest tests/test_cli.py -q`
Expected: FAIL with old behavior mismatch

- [ ] **Step 3: 增加统一运行前检查**
- [ ] **Step 4: 错误提示中明确下一步命令**
- [ ] **Step 5: 运行主链路测试**

Run: `python -m pytest tests/test_cli.py tests/test_sync_engine.py -q`
Expected: PASS

### Task 9: 端到端文档与样例收尾

**Files:**
- Modify: `README.md`
- Modify: `AGENTS.md`
- Modify: `docs/user-guide.md`
- Modify: `docs/examples/config.example.toml`

- [ ] **Step 1: 更新“首次使用”示例命令**

```text
auth login -> doclibs bind -> drive grant -> bootstrap -> once
```

- [ ] **Step 2: 增加常见失败排查**
- [ ] **Step 3: 明确哪些状态写入配置，哪些状态写入本地状态库**
- [ ] **Step 4: 人工通读文档，确认术语统一**

Run: `Get-Content README.md`, `Get-Content docs/user-guide.md`
Expected: 读者可以只靠文档完成首次配置

### Task 10: 全量回归

**Files:**
- Test: `tests/`

- [ ] **Step 1: 运行全量测试**

Run: `python -m pytest -q`
Expected: PASS

- [ ] **Step 2: 用真实配置做手工冒烟**

Run: `python .\\run_sync.py auth status --config .\\config.toml`
Expected: 能正确显示用户授权状态

- [ ] **Step 3: 真实联调最小链路**

Run: `python .\\run_sync.py doclibs list --config .\\config.toml`
Expected: 已登录用户能看到可见文档库

- [ ] **Step 4: 真实联调盘授权**

Run: `python .\\run_sync.py drive grant --config .\\config.toml`
Expected: 成功或返回明确的已授权状态

- [ ] **Step 5: 用应用授权再次验证文档库可见性**

Run: `python .\\run_sync.py doclibs list --config .\\config.toml`
Expected: 目标盘完成授权后，应用可见列表中包含该盘

- [ ] **Step 6: 真实同步**

Run: `python .\\run_sync.py bootstrap --config .\\config.toml`
Expected: 目标 drive 已授权时成功初始化远端目录

## 实施注意事项

- 用户授权接口仍需以官方文档最终核对为准
- 如果官方不允许本地回调模式，需要回退为“手工复制授权码”方案，但应作为次选
- 如果某些接口要求 user token，而另一些要求 tenant token，必须在 client/service 边界清晰区分
- 不要把用户 token 直接写进 `config.toml`

## 完成标志

满足以下条件才算完成：

1. 用户可通过 `auth login` 完成首次用户授权
2. 用户可通过 `doclibs bind` 看到并选择目标文档库
3. 用户可通过 `drive grant` 完成目标盘授权
4. `bootstrap/once/watch` 在准备充分后全程无交互
5. 文档已同步更新且能指导真实首次联调
