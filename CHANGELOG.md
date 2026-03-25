# Changelog

本文档记录 `wps-drive-sync` 的公开版本变化。

## [0.1.0] - 2026-03-25

### Added

- 初始发布版本，提供“本地目录 -> WPS 云文档”的单向同步能力
- 用户授权登录：`auth login / status / logout`
- 文档库发现与绑定：`doclibs list / resolve / bind`
- 远端目录初始化：`bootstrap`
- 单次同步：`once`
- 常驻监听同步：`watch`
- 自检命令：`doctor`
- 状态汇总命令：`sync status`
- 回收站命令：`recycle list / restore / purge`
- 多目录同步支持，自动使用监听目录名作为远端前缀
- 冲突副本策略：保留远端原文件，本地版本上传到 `__local_sync_conflicts__`
- 本地删除映射到 WPS 一级回收站
- `watch.log_level` 支持 `quiet / summary / standard / verbose`
- 发布版中文文档、示例配置、MIT License

### Changed

- 项目英文名统一为 `wps-drive-sync`
- Python 包名统一为 `wps_drive_sync`
- 中文名称统一为“WPS云文档同步工具”
- 当前推荐运行模式统一为 `sync.auth_mode = "user"`

### Verified

- 真实联调已验证用户授权态下的文档库发现、子目录创建、文件上传、文件更新、文件删除
- `watch` 已验证创建、修改、删除、重命名、原子替换写入等场景
- 发布收尾时全量测试通过：`94 passed`

### Known Limitations

- 当前“应用授权直接写盘”的正式授权模型仍需进一步确认，暂不作为默认运行路径
- 回收站接口在部分租户/权限模型下仍可能受到资源可见性限制
- 当前版本只支持单向同步，不消费 WPS 侧回调，也不做双向同步
