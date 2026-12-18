from enum import Enum

from pydantic import BaseModel, Field, model_validator

from docling_rag_api.models.document import ConversionStatus, DocumentPage


class ChunkContentType(str, Enum):
    """Tipo predominante de conteúdo presente no chunk."""

    TEXT = "text"
    TABLE = "table"
    LIST = "list"
    MIXED = "mixed"


class ChunkMetadata(BaseModel):
    """Metadados estruturais e de rastreabilidade para citação e filtragem no RAG."""

    document_name: str = Field(..., description="Nome identificador do documento.")
    section_title: str = Field(..., description="Título da seção atual do chunk.")
    section_path: str = Field(
        ...,
        description="Caminho hierárquico completo da seção (ex.: '7. DAS DIRETRIZES > 7.1. Cuidados Gerais').",
    )
    page_number: int = Field(
        ...,
        ge=1,
        description="Página inicial/principal do chunk no documento original.",
    )
    pages: list[int] = Field(
        ...,
        min_length=1,
        description="Lista ordenada de páginas cobertas pelo chunk.",
    )
    chunk_index: int = Field(..., ge=0, description="Índice sequencial do chunk no documento.")
    content_type: ChunkContentType = Field(
        ...,
        description="Tipo de conteúdo predominante no chunk (text, table, list, mixed).",
    )
    char_count: int = Field(..., ge=0, description="Total de caracteres do conteúdo do chunk.")
    word_count: int = Field(..., ge=0, description="Total aproximado de palavras do chunk.")


class DocumentChunk(BaseModel):
    """Representa um chunk pronto para geração de embeddings e indexação vetorial."""

    chunk_index: int = Field(..., ge=0, description="Índice sequencial do chunk.")
    content: str = Field(..., description="Texto completo do chunk.")
    metadata: ChunkMetadata = Field(..., description="Metadados de rastreabilidade do chunk.")


class ChunkMarkdownRequest(BaseModel):
    """Entrada para segmentação híbrida (seção + página) de Markdown já sanitizado."""

    document_name: str = Field(
        default="documento",
        min_length=1,
        description="Nome do documento usado nos metadados e citações.",
    )
    markdown_content: str = Field(
        default="",
        description="Markdown completo opcional caso 'pages' não seja enviado.",
    )
    pages: list[DocumentPage] = Field(
        default_factory=list,
        description="Lista de páginas sanitizadas com page_number preservado.",
    )
    max_chars: int = Field(
        default=1400,
        ge=100,
        le=20000,
        description="Tamanho máximo alvo de cada chunk em caracteres.",
    )
    overlap_chars: int = Field(
        default=150,
        ge=0,
        le=5000,
        description="Quantidade máxima de caracteres de sobreposição no sub-chunking.",
    )
    strict_page_split: bool = Field(
        default=False,
        description="Se True, força quebra de chunk ao mudar de página mesmo dentro da mesma seção.",
    )
    include_section_header: bool = Field(
        default=True,
        description="Se True, inclui o caminho hierárquico da seção no início de cada chunk.",
    )

    @model_validator(mode="after")
    def _validate_overlap(self) -> "ChunkMarkdownRequest":
        if self.overlap_chars >= self.max_chars:
            raise ValueError("'overlap_chars' deve ser menor que 'max_chars'.")
        return self


class ChunkMarkdownResponse(BaseModel):
    """Resposta da etapa de chunking híbrido pronta para ingestão no banco vetorial."""

    status: ConversionStatus = Field(
        default=ConversionStatus.SUCCESS,
        description="Resultado da operação de chunking.",
    )
    document_name: str = Field(..., description="Nome do documento processado.")
    total_chunks: int = Field(..., ge=0, description="Quantidade total de chunks gerados.")
    chunks: list[DocumentChunk] = Field(
        default_factory=list,
        description="Lista ordenada de chunks com metadados de seção e página.",
    )
