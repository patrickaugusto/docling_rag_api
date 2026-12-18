from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status

from docling_rag_api.config.settings import Settings, get_settings
from docling_rag_api.models.chunking import ChunkMarkdownRequest, ChunkMarkdownResponse
from docling_rag_api.models.document import (
    MarkdownConversionResponse,
    MarkdownSanitizeRequest,
    MarkdownSanitizeResponse,
)
from docling_rag_api.services.chunker import ChunkConfig, MarkdownChunker
from docling_rag_api.services.markdown_cleaner import CleanerConfig, MarkdownCleaner
from docling_rag_api.services.pdf_converter import PdfConversionError, PdfConverterService


class ConversionController:
    """Coordena validação de upload, conversão via Docling e sanitização de Markdown."""

    def __init__(
        self,
        settings: Settings | None = None,
        converter_service: PdfConverterService | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._converter_service = converter_service or PdfConverterService(
            settings=self._settings
        )

    async def convert_pdf(self, file: UploadFile) -> MarkdownConversionResponse:
        if not file.filename or not file.filename.lower().endswith(".pdf"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Apenas arquivos com extensão .pdf são aceitos.",
            )

        content = await file.read()
        file_size = len(content)
        max_bytes = self._settings.max_upload_size_mb * 1024 * 1024

        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O arquivo PDF enviado está vazio.",
            )

        if file_size > max_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"O arquivo excede o limite máximo de {self._settings.max_upload_size_mb} MB.",
            )

        temp_dir = Path(self._settings.temp_dir)
        temp_dir.mkdir(parents=True, exist_ok=True)
        temp_file_path = temp_dir / f"{uuid4().hex}_{Path(file.filename).name}"

        try:
            temp_file_path.write_bytes(content)
            return self._converter_service.convert_pdf_to_markdown(
                file_path=temp_file_path,
                original_filename=file.filename,
                file_size_bytes=file_size,
            )
        except PdfConversionError as exc:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=str(exc),
            ) from exc
        finally:
            if temp_file_path.exists():
                temp_file_path.unlink(missing_ok=True)
            await file.close()

    def sanitize_markdown(self, payload: MarkdownSanitizeRequest) -> MarkdownSanitizeResponse:
        if not payload.markdown_content.strip() and not payload.pages:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe 'markdown_content' ou 'pages' para sanitização.",
            )

        cleaner = MarkdownCleaner(
            config=CleanerConfig(
                remove_images=payload.remove_images,
                remove_summary=payload.remove_summary,
                remove_signature_lines=payload.remove_signature_lines,
                remove_signature_captions=payload.remove_signature_captions,
                normalize_tables=payload.normalize_tables,
                tables_as_records=payload.tables_as_records,
                normalize_headings=payload.normalize_headings,
                max_consecutive_newlines=payload.max_consecutive_newlines,
            )
        )

        if payload.pages:
            cleaned_pages, full_markdown = cleaner.clean_pages(payload.pages)
        else:
            cleaned_pages = []
            full_markdown = cleaner.clean(payload.markdown_content)

        return MarkdownSanitizeResponse(
            markdown_content=full_markdown,
            pages=cleaned_pages,
            char_count=len(full_markdown),
            word_count=len(full_markdown.split()),
        )

    def chunk_markdown(self, payload: ChunkMarkdownRequest) -> ChunkMarkdownResponse:
        if not payload.markdown_content.strip() and not any(
            page.markdown_content.strip() for page in payload.pages
        ):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Informe 'markdown_content' ou 'pages' com conteúdo para chunking.",
            )

        document_name = payload.document_name.strip() or "documento"
        chunker = MarkdownChunker(
            config=ChunkConfig(
                document_name=document_name,
                max_chars=payload.max_chars,
                overlap_chars=payload.overlap_chars,
                strict_page_split=payload.strict_page_split,
                include_section_header=payload.include_section_header,
            )
        )
        chunks = chunker.chunk(
            pages=payload.pages,
            markdown_content=payload.markdown_content,
        )

        return ChunkMarkdownResponse(
            document_name=document_name,
            total_chunks=len(chunks),
            chunks=chunks,
        )