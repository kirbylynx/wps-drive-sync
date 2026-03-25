# WPS 上传接口联调备忘

本文记录 2026-03-25 在真实环境联调确认过的 WPS 文件上传细节，避免后续重复踩坑。

## 参考文档

- 请求文件上传信息  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file-transfer/get-upload-file
- 上传实体文件  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file-transfer/upload-file
- 提交文件上传完成  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file-transfer/complete-upload-file
- 新建文件（夹）  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file/create-file
- 获取子文件列表  
  https://365.kdocs.cn/3rd/open/documents/app-integration-dev/wps365/server/yundoc/file/get-file-list

## 已确认结论

### 1. 获取子文件列表必须带分页参数

- 接口：`GET /v7/drives/{drive_id}/files/{parent_id}/children`
- 实测裸调会返回：`400000004(请求参数不支持)`
- 当前可用参数组合：
  - `page_size=100`
  - `page_num=1`

虽然官方文档写的是 `page_token` 分页，但当前公网接口实测接受 `page_num/page_size`。

### 2. 新建目录的字段名是 `file_type`

- 接口：`POST /v7/drives/{drive_id}/files/{parent_id}/create`
- 目录创建请求体应为：

```json
{
  "name": "目录名",
  "file_type": "folder"
}
```

如果传 `type=folder`，实测会返回：`400000004(请求参数不支持)`。

### 3. request_upload 不能传单独的 `sha256`

- 接口：`POST /v7/drives/{drive_id}/files/{parent_id}/request_upload`
- 官方文档与实测一致，请求体应使用 `hashes` 数组
- 公网场景下，至少传 `md5` 和 `sha256` 中的一种；联调中使用两者同时传入

示例：

```json
{
  "name": "smoke.txt",
  "size": 123,
  "hashes": [
    {
      "sum": "md5-hex",
      "type": "md5"
    },
    {
      "sum": "sha256-hex",
      "type": "sha256"
    }
  ]
}
```

更新上传时附加：

```json
{
  "file_id": "目标文件ID"
}
```

### 4. 上传实体文件也需要签名

- 第二步不是匿名 `PUT`
- 对 `store_request.url` 发起上传时，仍需要附带：
  - `Authorization: Bearer {access_token}`
  - `Content-Type: application/octet-stream`
  - `X-Kso-Date`
  - `X-Kso-Authorization`

如果直接裸 `PUT`，实测会返回：

```json
{"result":"userNotLogin","msg":"userNotLogin"}
```

### 5. commit_upload 仍走 OpenAPI

- 接口：`POST /v7/drives/{drive_id}/files/{parent_id}/commit_upload`
- 当前只需提交：

```json
{
  "upload_id": "request_upload 返回的 upload_id"
}
```

### 6. 回收站列表同样要求分页参数

- 接口：`GET /v7/deleted_files`
- 实测如果只传 `drive_id`，会返回：`400000004(请求参数不支持)`
- 当前已确认可用的查询参数组合：
  - `drive_id`
  - `page_num=1`
  - `page_size=100`

这意味着回收站接口和 `children` 接口一样，公网实际行为比静态文档更严格，调用时需要主动补齐分页参数。

## 当前联调结果

- 用户授权下：
  - 可以列出 `doclibs`
  - 可以读取目标盘文件列表
  - 可以在隔离子目录内完成三步上传
- 2026-03-25 已成功写入测试文件：
  - 目标盘：`<configured drive_id>`
  - 隔离目录：`<configured root_path>`
  - 文件名：`smoke.txt`
- 2026-03-25 已确认删除链路本身可用：
  - `once` 删除本地文件后，服务端返回 `recycled=1`
  - `recycle list` 的请求格式问题已修正
  - 当前剩余阻塞为权限/资源可见性，而不是参数格式
- 2026-03-25 已确认 `watch` 能处理原子替换写入：
  - 先写临时文件再 `replace()` 覆盖目标文件，仍能正确收敛为一次更新
- 2026-03-25 已确认冲突副本链路可用：
  - 远端被外部更新、本地随后更新时，会在 `__local_sync_conflicts__` 下生成冲突副本
  - 修复后，后续空跑 `once/reconcile` 不会重复生成新的冲突副本

## 尚未彻底解决

- “将盘授权给应用”的正式链路仍需继续核对
- 当前 `open_link` 与 `permissions/batch_create` 的主体模型，和早先口径存在差异
- 回收站查询当前仍受权限模型限制：
  - 应用态在目标盘上实测返回 `403013002(组成员不存在)`
  - 用户态若未申请 `kso.deleted_file.read` 相关 scope，会返回 `invalid_scope`
- 后续应继续以官方结构化文档与真实接口返回为准
