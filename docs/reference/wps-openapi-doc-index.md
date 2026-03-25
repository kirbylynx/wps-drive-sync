# WPS OpenAPI 文档索引

本索引用于集中保存本项目已使用的 WPS 官方文档入口，避免后续重复查找。

## 1. 认证与授权

- 认证与授权概述  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/summary
- 企业自建应用授权流程  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/app-authorization/self-authorization-flow
- 获取租户 access_token  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/certification-authorization/get-token/selfapp-tenant-access-token
- KSO-1 签名说明  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/api-description/signature-description
- 用户授权与盘授权备忘  
  [wps-user-auth-drive-grant-notes.md](wps-user-auth-drive-grant-notes.md)

## 2. 团队文档库发现

- 获取团队文档库列表（`GET /v7/doclibs`）  
  用于文档库发现与 `drive.id -> drive_id` 解析。  
  https://openapi.wps.cn/v7/doclibs

## 3. 云文档核心接口

- 获取盘列表（`GET /v7/drives`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/drive/get-drive-list
- 新建盘（`POST /v7/drives/create`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/drive/create-drive
- 获取子文件列表（`GET /v7/drives/{drive_id}/files/{parent_id}/children`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file/get-file-list
- 新建文件（夹）（`POST /v7/drives/{drive_id}/files/{parent_id}/create`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file/create-file
- 请求上传（`POST /v7/drives/{drive_id}/files/{parent_id}/request_upload`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file-transfer/get-upload-file
- 提交上传（`POST /v7/drives/{drive_id}/files/{parent_id}/commit_upload`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file-transfer/complete-upload-file
- 删除文件（`POST /v7/drives/{drive_id}/files/{file_id}/delete`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file/delete-file

## 4. 回收站接口

- 回收站列表（`GET /v7/deleted_files`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/recycle-bin-management/list-files
- 回收站恢复（`POST /v7/deleted_files/{file_id}/restore`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/recycle-bin-management/restore-file
- 一级回收站批量删除（`POST /v7/deleted_files/batch_delete`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/recycle-bin-management/batch-delete-files
- 二级回收站删除（`POST /v7/second_deleted_files/{file_id}/delete`）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/recycle-bin-management/delete-second-deleted-file

## 5. 本项目中的使用约定

- 运行态主键：`remote.drive_id`
- 发现态辅助字段：`remote.doclib_name`
- 首次推荐使用 `doclibs bind` 绑定文档库
- `bootstrap/once/watch` 不做交互，只消费已解析出的目标 drive
- 文档库发现能力已确认需要进一步补齐“用户授权 + 目标盘授权给应用”
