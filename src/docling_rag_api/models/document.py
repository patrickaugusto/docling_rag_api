from datetime import datetime, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field


class ConversionStatus(str, Enum):
    """Status do processamento de conversão do documento."""

    SUCCESS = "success"
    FAILED = "failed"


class DocumentPage(BaseModel):
    """Representa o conteúdo Markdown extraído de uma página específica do PDF."""

    page_number: int = Field(
        ...,
        ge=1,
        description="Número da página original no documento (iniciando em 1).",
    )
    markdown_content: str = Field(
        ...,
        description="Conteúdo da página convertido para Markdown.",
    )
    char_count: int = Field(
        ...,
        ge=0,
        description="Total de caracteres do Markdown desta página.",
    )
    word_count: int = Field(
        ...,
        ge=0,
        description="Total aproximado de palavras desta página.",
    )


class DocumentMetadata(BaseModel):
    """Metadados extraídos ou associados ao documento convertido para RAG."""

    model_config = ConfigDict(str_strip_whitespace=True)

    filename: str = Field(..., description="Nome original do arquivo PDF enviado.")
    file_size_bytes: int = Field(..., ge=0, description="Tamanho do arquivo em bytes.")
    page_count: int | None = Field(
        default=None,
        ge=1,
        description="Quantidade de páginas identificadas no documento, quando disponível.",
    )
    char_count: int = Field(..., ge=0, description="Total de caracteres do Markdown gerado.")
    word_count: int = Field(..., ge=0, description="Total aproximado de palavras no Markdown.")
    ocr_enabled: bool = Field(
        default=False,
        description="Indica se o OCR foi habilitado durante a conversão.",
    )
    converted_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Carimbo de data/hora (UTC) da conclusão da conversão.",
    )


class MarkdownConversionResponse(BaseModel):
    """Resposta padrão da API contendo o Markdown pronto para chunking/embedding."""

    status: ConversionStatus = Field(
        default=ConversionStatus.SUCCESS,
        description="Resultado da operação de conversão.",
    )
    markdown_content: str = Field(
        ...,
        description="Conteúdo completo do PDF convertido para Markdown estruturado.",
    )
    pages: list[DocumentPage] = Field(
        default_factory=list,
        description="Conteúdo dividido por página para rastreabilidade e citação no RAG.",
    )
    metadata: DocumentMetadata = Field(
        ...,
        description="Metadados do documento e estatísticas básicas do texto extraído.",
    )


class ErrorResponse(BaseModel):
    """Contrato padrão de erro da API."""

    status: ConversionStatus = Field(
        default=ConversionStatus.FAILED,
        description="Indica falha no processamento.",
    )
    detail: str = Field(..., description="Descrição legível do erro ocorrido.")
    error_code: str | None = Field(
        default=None,
        description="Código identificador opcional para depuração ou integração.",
    )