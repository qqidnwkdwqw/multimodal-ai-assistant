---
type: file
node_id: file__src__web_api__config
source_path: src/web_api/config.py
graph_level: 3
tags:
  - file
  - web
  - config
  - project-map
  - graph-level-3
---
# config.py（Web API）

## 文件路径

`src/web_api/config.py`

## 所属目录

- [[10_目录节点/dir__src__web_api]]

## 主要用途

Web 服务统一配置（冻结 dataclass `WebConfig`），与 AI 核心的 `src/config.py` 相互独立。全部配置来自 `WEB_*` 环境变量（缺失/非法回退默认值），运行期只读。

## 类与字段清单

### 类 `WebConfig`（冻结）

- `host`（str）：默认 `"127.0.0.1"`；局域网模式设为 `0.0.0.0`。
- `port`（int）：默认 `8000`。
- `access_token`（str | None）：默认 None（不校验）；配置后除健康状态外全部接口需携带。
- `cors_origins`（tuple[str, ...]）：默认空（仅同源）。
- `max_upload_mb` / `max_upload_files` / `max_pdf_pages`：默认 `100` / `50` / `2000`。
- `ai_workers`（int）：默认 `2`（AI 线程池规模）。
- `allowed_import_dirs`（tuple[str, ...]）：默认空（目录导入完全禁止）。
- 路径字段：`project_root` / `frontend_dist` / `observability_db` / `job_artifact_root` / `upload_root` / `registry_path`（None 表示用 DocumentManager 默认注册库路径）。
- 派生属性：`lan_mode`（是否局域网监听）、`auth_enabled`（是否启用访问令牌）。

## 函数清单

- `load_web_config() -> WebConfig`（公开）：从环境变量构建配置。
- `_parse_int_env(name, default)` / `_parse_path_env(name)`（私有）：解析辅助。

## 依赖与调用

仅依赖标准库。被 `app.py`（装配）、`dependencies.py`（资源容器）、`services/*`（上传/实验路径安全）、`routers/system.py`（配置展示）使用。
