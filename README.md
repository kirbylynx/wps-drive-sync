# WPS Drive Sync

Language: English | [简体中文](README.zh-CN.md)

`wps-drive-sync` is a Python command-line tool for Windows and Linux that syncs one or more local directories to WPS Cloud Documents in one direction: `local -> WPS`.

The recommended production flow is:

- Create and configure a WPS enterprise self-built application.
- Use user authorization to list visible document libraries.
- Select a target document library and write its `drive_id` back to the config file.
- Run `bootstrap / once / watch` in user authorization mode.

This flow has been validated with real integration testing and is the recommended path for the current version.

## Features

- One-way sync: `local -> WPS`
- Single-directory and multi-directory sync
- Automatic remote prefixes for multiple local roots, based on each watched directory name
- New file upload and mapped file update
- Local deletion mapped to the WPS first-level recycle bin
- Conflict handling that preserves the remote file and uploads the local version as a conflict copy
- Hybrid `watchdog + periodic reconcile` sync model
- User login, document library discovery, config write-back, doctor checks, and sync status reporting

## Recommended Architecture

The current version recommends:

- `sync.auth_mode = "user"`
- `doclibs bind` to bind the target document library
- `remote.root_path` pointing to an isolated subdirectory inside the document library

This avoids operating directly on existing files in the document library root and also avoids making the still-experimental application drive grant flow a required step for normal syncing.

## Prerequisites

### 1. Install Python

- Python 3.12 or later is required.

### 2. Create a WPS Enterprise Self-Built Application

Create an enterprise self-built application in the WPS Open Platform and record:

- `app_id`
- `app_key`

Make sure the application is available to your tenant and has passed any required review or approval process.

### 3. Configure the User Authorization Callback URL

In the WPS developer console, configure the user authorization callback URL. The default local callback URL is:

```text
http://127.0.0.1:17935/callback
```

If you change `redirect_host` or `redirect_port` in the config file, keep the WPS console setting in sync.

### 4. Configure Application Scopes

The recommended minimum scopes are:

- `kso.drive.readwrite`
- `kso.file.readwrite`
- `kso.file_permission.readwrite`
- `kso.doclib.read`

If you need recycle bin commands, also confirm these scopes:

- `kso.deleted_file.read`
- `kso.deleted_file.readwrite`

### 5. Prepare Local Directories

For the first integration run:

- Use a dedicated test directory.
- Configure `remote.root_path` as an isolated subdirectory, for example `/team/docs/local-sync`.

Do not point the sync target at the document library root on the first run.

## Installation

### Option 1: Editable Install

```powershell
python -m pip install -e .
```

Development dependencies:

```powershell
python -m pip install -e .[dev]
```

### Option 2: Run the Repository Launcher

If installing the console script is inconvenient on your machine, run the launcher directly:

```powershell
python .\run_sync.py <command>
```

## Configuration

See [docs/examples/config.example.toml](docs/examples/config.example.toml).

Before release or local testing, copy the example into a local config file:

```powershell
Copy-Item .\docs\examples\config.example.toml .\config.toml
```

Then fill in these fields.

### `[auth]`

- `app_id`
- `app_key`
- `enable_kso_sign`
- `redirect_host`
- `redirect_port`

### `[remote]`

- `drive_id`
  Runtime target identifier. It can be empty initially and later written by `doclibs bind`.
- `doclib_name`
  Optional helper field for document library discovery. It can be empty initially.
- `root_path`
  Target subdirectory inside the document library, for example `/team/docs/local-sync`.

### `[sync]`

- `auth_mode`
  The recommended value is `user`.
- `state_db_path`
  Local SQLite state database path. The default is `.wps-drive-sync/state.db`.

### `[watch]`

- `paths`
  Local directory list to watch.
- `recursive`
- `debounce_seconds`
- `log_level`
  Supported values: `quiet / summary / standard / verbose`.

Normal `watch` logs include a local timestamp with millisecond precision:

```text
YYYY-MM-DD HH:MM:SS.mmm
```

## First Run

### Step 1: Log in with User Authorization

```powershell
python .\run_sync.py auth login --config .\config.toml
```

Check login status:

```powershell
python .\run_sync.py auth status --config .\config.toml
```

### Step 2: List Visible Document Libraries

```powershell
python .\run_sync.py doclibs list --config .\config.toml
```

The output shows document libraries visible to the authorized user and their `drive_id` values.

### Step 3: Bind the Target Document Library

The recommended path is interactive binding:

```powershell
python .\run_sync.py doclibs bind --config .\config.toml
```

After binding, the selected `drive_id` is written back to the config file.

If you already know the document library name, you can also run:

```powershell
python .\run_sync.py doclibs resolve --config .\config.toml --name "Target Document Library" --write-config
```

### Step 4: Run Doctor Checks

```powershell
python .\run_sync.py doctor --config .\config.toml
```

Recommended checks to confirm:

- The config is readable.
- The user is logged in.
- `watch.paths` exists.
- `drive_id` is configured.
- `/v7/doclibs` is accessible.

### Step 5: Bootstrap Remote Directories

```powershell
python .\run_sync.py bootstrap --config .\config.toml
```

This ensures the target sync directory and conflict directory exist.

### Step 6: Run One Sync

```powershell
python .\run_sync.py once --config .\config.toml
```

For the first run, verify:

- The remote target path is the expected subdirectory.
- Existing document library content was not touched unexpectedly.
- New and modified files sync correctly.

### Step 7: Start Watch Mode

```powershell
python .\run_sync.py watch --config .\config.toml
```

## Multi-Directory Sync

With one watched directory:

- Local `report.docx -> remote report.docx`

With multiple watched directories:

- `C:/data/alpha/report.docx -> alpha/report.docx`
- `D:/data/beta/report.docx -> beta/report.docx`

If multiple watched directories have the same directory name, for example both are named `shared`, the program fails explicitly instead of guessing a mapping and risking remote path collisions.

## Sync Semantics

### New Files

- Uses the WPS three-step upload flow.

### Updates to Mapped Files

- Reuses the existing `file_id`.
- Requests upload information again and commits a new version.

### Local Deletions

- Moves the mapped remote file to the WPS first-level recycle bin by default.

### Conflicts

When both the local file and remote file changed:

- The remote original is preserved.
- The local version is uploaded to `__local_sync_conflicts__`.
- The current state record is marked as `CONFLICT`.

## Common Commands

```text
wps-drive-sync bootstrap --config <path>
wps-drive-sync once --config <path>
wps-drive-sync watch --config <path>
wps-drive-sync doctor --config <path>
wps-drive-sync sync status --config <path>

wps-drive-sync auth login --config <path>
wps-drive-sync auth status --config <path>
wps-drive-sync auth logout --config <path>

wps-drive-sync doclibs list --config <path>
wps-drive-sync doclibs resolve --config <path> [--name <doclib_name>] [--write-config]
wps-drive-sync doclibs bind --config <path>

wps-drive-sync drive grant --config <path>
wps-drive-sync drive status --config <path>

wps-drive-sync recycle list --config <path>
wps-drive-sync recycle restore --config <path> <file_id>
wps-drive-sync recycle purge --config <path> --target {second|permanent} <file_id...>
```

If the console script is not installed, replace `wps-drive-sync` with:

```powershell
python .\run_sync.py <command>
```

## Troubleshooting

### `doclibs list` Is Empty

Check:

- Whether `auth login` has completed.
- Whether the authorized user can actually see the target document library.
- Whether `kso.doclib.read` is active in the current authorization scope.

### `doclibs list` Returns `403 invalid_scope`

This usually means the current user token does not include the document library scope. The common fix is to re-authorize:

```powershell
python .\run_sync.py auth logout --config .\config.toml
python .\run_sync.py auth login --config .\config.toml
```

### No Logs After Starting `watch`

Check `watch.log_level`:

- `quiet`: normal sync activity is not printed.
- `summary`: prints sync summaries only.
- `standard`: prints summaries and key paths.
- `verbose`: also prints watcher event details and trigger reasons.

### Check Current Sync Status

```powershell
python .\run_sync.py sync status --config .\config.toml
```

## Reference

- [User Guide](docs/user-guide.md)
- [WPS OpenAPI Document Index](docs/reference/wps-openapi-doc-index.md)
- [WPS API Quick Reference](docs/reference/wps-openapi-quick-reference.md)
- [User Authorization and Drive Grant Notes](docs/reference/wps-user-auth-drive-grant-notes.md)

Official WPS documentation:

- [Authentication and Authorization Overview](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/summary)
- [Enterprise Self-Built Application Authorization Flow](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/app-authorization/self-authorization-flow)
- [User Authorization Flow](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/user-authorization/flow)
- [Get User Access Token](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/get-token/get-user-access-token)
- [Refresh User Access Token](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/get-token/refresh-user-access-token)
- [KSO-1 Signature Description](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/api-description/signature-description)
- [Cloud Documents Domain Overview](https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/introduce)

## Development and Testing

Run tests:

```powershell
python -m pytest -q
```

Show help:

```powershell
python .\run_sync.py --help
```

## Release Notes

The first public release is expected to use:

- Version: `0.1.0`
- Git tag: `v0.1.0`

Before publishing, see:

- [Changelog](CHANGELOG.md)
- [Release Checklist](docs/release-checklist.md)

## License

This project is licensed under the [MIT License](LICENSE).
