"""Web API 层统一配置：从 WEB_* 环境变量读取，与 AI 核心配置相互独立。"""

import os
from dataclasses import dataclass
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _parse_int_env(name: str, default: int) -> int:
    """读取整数环境变量，缺失或非法时返回默认值。"""

    raw = os.getenv(name)

    if raw is None or not raw.strip():
        return default

    try:
        return int(raw)
    except ValueError:
        return default


def _parse_path_env(name: str) -> Path | None:
    """读取路径环境变量，缺失时返回 None。"""

    raw = os.getenv(name)

    if raw is None or not raw.strip():
        return None

    return Path(raw.strip())


@dataclass(frozen=True)
class WebConfig:
    """Web 服务配置（冻结，运行期只读）。"""

    # 服务监听地址与端口；局域网模式需显式改为 0.0.0.0
    host: str = "127.0.0.1"
    port: int = 8000

    # 访问令牌；配置后除健康状态外的全部接口必须携带
    access_token: str | None = None

    # 允许跨域的来源列表；默认空表示仅允许同源访问
    cors_origins: tuple[str, ...] = ()

    # 上传限制
    max_upload_mb: int = 100
    max_upload_files: int = 50
    max_pdf_pages: int = 2000

    # AI 任务线程池规模（进程内执行器，见 services/executor.py）
    ai_workers: int = 2

    # 服务器端目录导入白名单；默认空表示完全禁止
    allowed_import_dirs: tuple[str, ...] = ()

    # 数据与产物路径
    project_root: Path = PROJECT_ROOT
    frontend_dist: Path = PROJECT_ROOT / "web" / "dist"
    observability_db: Path = (
        PROJECT_ROOT
        / "data" / "processed" / "observability" / "observability.sqlite3"
    )
    job_artifact_root: Path = (
        PROJECT_ROOT
        / "data" / "processed" / "observability" / "jobs"
    )
    upload_root: Path = (
        PROJECT_ROOT / "data" / "processed" / "uploads"
    )

    # None 表示使用 DocumentManager 的默认注册库路径
    registry_path: Path | None = None

    @property
    def lan_mode(self) -> bool:
        """是否以局域网模式监听。"""

        return self.host not in ("127.0.0.1", "localhost")

    @property
    def auth_enabled(self) -> bool:
        """是否启用访问令牌校验。"""

        return bool(self.access_token)


def load_web_config() -> WebConfig:
    """从 WEB_* 环境变量构建配置，缺失时使用默认值。"""

    origins = tuple(
        origin.strip()
        for origin in os.getenv("WEB_CORS_ORIGINS", "").split(",")
        if origin.strip()
    )

    import_dirs = tuple(
        directory.strip()
        for directory in os.getenv(
            "WEB_ALLOWED_IMPORT_DIRS", ""
        ).split(";")
        if directory.strip()
    )

    registry_path = _parse_path_env("WEB_REGISTRY_PATH")

    return WebConfig(
        host=os.getenv("WEB_HOST", "127.0.0.1").strip()
        or "127.0.0.1",
        port=_parse_int_env("WEB_PORT", 8000),
        access_token=os.getenv("WEB_ACCESS_TOKEN") or None,
        cors_origins=origins,
        max_upload_mb=_parse_int_env("WEB_MAX_UPLOAD_MB", 100),
        max_upload_files=_parse_int_env("WEB_MAX_UPLOAD_FILES", 50),
        max_pdf_pages=_parse_int_env("WEB_MAX_PDF_PAGES", 2000),
        ai_workers=max(_parse_int_env("WEB_AI_WORKERS", 2), 1),
        allowed_import_dirs=import_dirs,
        registry_path=registry_path,
    )
