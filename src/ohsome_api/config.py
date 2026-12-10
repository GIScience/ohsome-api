from pathlib import Path

from pydantic import BaseModel, FilePath, computed_field
from pydantic_settings import BaseSettings, SettingsConfigDict

# NOTE: Logging is configured in `ohsome_api/__init__.py

MB = 1024 * 1024


class DatabaseConfig(BaseModel):
    user: str = "ohsomedb"
    password: str = "ohsomedb"  # noqa: S105
    host: str = "localhost"
    port: int = 5432
    dbname: str = "ohsomedb"
    schemaname: str = "current"
    application_name: str = "ohsome-api"
    pool_acquire_timeout: int = 10
    pool_min_size_stats: int = 1
    pool_max_size_stats: int = 10
    pool_min_size_extraction: int = 0
    pool_max_size_extraction: int = 10
    timeout_stats: int | float = 60 * 3
    timeout_extraction: int | float = 60 * 3
    aoi_clusters_max: int = 5
    work_mem: str = "256MB"
    time_boundaries_check_days: int = 365
    batch_size_extraction_features: int = 10000
    batch_size_extraction_collections: int = 200
    # Max raw payload (geom, strings, tags) per extraction batch. In-memory size
    # of a batch (Python rows + Arrow conversion) is roughly 10x this value.
    batch_mem_bytes: int = 20 * MB
    debug: bool = False  # Whether to run EXPLAIN ANALYZE for every query

    model_config = SettingsConfigDict(
        frozen=True,
    )

    @computed_field
    @property
    def connection_string(self) -> str:
        return "postgresql://{user}:{password}@{host}:{port}/{dbname}?application_name={application_name}".format(
            user=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            dbname=self.dbname,
            application_name=self.application_name,
        )


class Config(BaseSettings):
    ohsomedb: DatabaseConfig = DatabaseConfig()
    log_config: FilePath = Path(Path(__file__).parent / "log_config.yaml").resolve()
    root_path: str = ""
    docs_path: str | None = None
    external_docs_url: str = "https://docs.ohsome.org/ohsome-api/stable"
    time_series_size_limit: int = 1_000  # rows
    group_by_time_series_size_limit: int = 1_000_000  # rows
    # TODO: evaluate if we need this and how to configure
    # Max duration of an extraction download in seconds. Below the 3 minute
    # timeout of the gateway, so that the API ends the download first.
    timeout_extraction_response: int | float = 60 * 3 - 10
    model_config = SettingsConfigDict(
        env_prefix="OHSOME_API__",
        env_nested_delimiter="__",
        frozen=True,
    )


CONFIG = Config()
