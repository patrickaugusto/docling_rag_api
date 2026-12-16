from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Configurações globais da API Docling RAG."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Metadados da API
    app_name: str = "Docling RAG Ingestion API"
    app_version: str = "0.1.0"
    debug: bool = True
    api_prefix: str = "/api/v1"

    # Regras de upload e arquivos temporários
    max_upload_size_mb: int = 20
    allowed_extensions: list[str] = [".pdf"]
    temp_dir: Path = Path("tmp/uploads")

    # Opções padrão do Docling (úteis para testar qualidade no pipeline RAG)
    docling_do_ocr: bool = False
    docling_do_table_structure: bool = True

    @property
    def max_upload_size_bytes(self) -> int:
        """Retorna o limite máximo de upload em bytes."""
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Retorna uma instância em cache das configurações da aplicação."""
    return Settings()