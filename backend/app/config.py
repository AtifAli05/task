import re
from functools import lru_cache
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Principal(BaseModel):
    org: str = Field(pattern=r"^[\w.-]{1,64}$")
    actor: str = Field(pattern=r"^[\w.@-]{1,100}$")
    role: Literal["analyst", "reviewer"]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", env_file="../.env")
    audit_key: SecretStr = SecretStr("")
    oidc_issuer: str = ""
    oidc_audience: str = ""
    oidc_jwks: str = ""
    postgres_password: SecretStr = SecretStr("")
    redis_password: SecretStr = SecretStr("")
    db_host: str = "db"
    redis_host: str = "redis"
    redis_port: int = 6379
    db_port: int = 5432
    principals: dict[str, Principal] = {}
    model_provider: Literal["openai", "azure"] = "openai"
    embed_provider: Literal["openai", "azure", "local"] = "openai"
    model_name: str = "gpt-4.1-mini"
    embed_name: str = "text-embedding-3-small"
    model_key: SecretStr = SecretStr("")
    embed_key: SecretStr = SecretStr("")
    azure_base_url: str = ""
    langsmith_key: SecretStr = SecretStr("")
    otel_endpoint: str = ""
    encoder_dir: str = "/models"
    corpus: str = "/knowledge_base/controls.json"

    @model_validator(mode="after")
    def validate_config(self):
        if any(not re.fullmatch("[0-9a-f]{64}", x) for x in self.principals):
            raise ValueError("Expected SHA-256 token digests")
        if "azure" in (self.model_provider, self.embed_provider) and not re.fullmatch(
            r"https://[a-zA-Z0-9.-]+/openai/v1/", self.azure_base_url
        ):
            raise ValueError("Set an HTTPS Azure v1 base URL")
        return self

    @property
    def database(self) -> str:
        password = quote(self.postgres_password.get_secret_value(), safe="")
        return f"postgresql+psycopg://sentinel:{password}@{self.db_host}:{self.db_port}/sentinel"

    @property
    def broker(self) -> str:
        password = quote(self.redis_password.get_secret_value(), safe="")
        return f"redis://:{password}@{self.redis_host}:{self.redis_port}/0"

    @property
    def can_embed(self):
        return self.embed_provider == "local" or bool(self.embed_key.get_secret_value())

    @property
    def embedding_id(self) -> str:
        if self.embed_provider == "local":
            return "local/MiniLM-L6-v2@751bff3/1536"
        return f"{self.embed_provider}/{self.embed_name}/1536"


@lru_cache
def settings() -> Settings:
    return Settings()
