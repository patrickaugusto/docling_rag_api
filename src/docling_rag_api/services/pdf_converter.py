from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from docling_rag_api.config.settings import Settings, get_settings
from docling_rag_api.models.document import (
    DocumentMetadata,
    DocumentPage,
    MarkdownConversionResponse,
)

PAGE_BREAK_PLACEHOLDER = "<!-- DOCLING_PAGE_BREAK -->"


class PdfConversionError(Exception):
    """Erro lançado quando a conversão do PDF com o Docling falha."""


class PdfConverterService:
    """Encapsula o DocumentConverter do Docling para extrair Markdown estruturado."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()
        self._converter = self._build_converter()

    def _build_converter(self) -> DocumentConverter:
        """Configura o pipeline padrão do Docling conforme as configurações."""
        pipeline_options = PdfPipelineOptions(
            do_ocr=self._settings.docling_do_ocr,
            do_table_structure=self._settings.docling_do_table_structure,
        )

        return DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=pipeline_options),
            }
        )

    def _split_markdown_by_pages(self, raw_markdown: str) -> list[DocumentPage]:
        """Divide o Markdown pelo placeholder de quebra de página do Docling."""
        raw_pages = raw_markdown.split(PAGE_BREAK_PLACEHOLDER)
        pages: list[DocumentPage] = []

        for page_index, page_content in enumerate(raw_pages, start=1):
            cleaned_page = page_content.strip()
            pages.append(
                DocumentPage(
                    page_number=page_index,
                    markdown_content=cleaned_page,
                    char_count=len(cleaned_page),
                    word_count=len(cleaned_page.split()),
                )
            )

        return pages

    def convert_pdf_to_markdown(
        self,
        file_path: Path,
        original_filename: str | None = None,
        file_size_bytes: int | None = None,
    ) -> MarkdownConversionResponse:
        """Converte integralmente um arquivo PDF em Markdown e retorna com metadados."""
        if not file_path.exists() or not file_path.is_file():
            raise PdfConversionError(f"Arquivo PDF não encontrado em: {file_path}")

        resolved_filename = original_filename or file_path.name
        resolved_size = (
            file_size_bytes if file_size_bytes is not None else file_path.stat().st_size
        )

        try:
            conversion_result = self._converter.convert(source=file_path)
            raw_markdown = conversion_result.document.export_to_markdown(
                page_break_placeholder=PAGE_BREAK_PLACEHOLDER
            )
        except Exception as exc:
            raise PdfConversionError(
                f"Falha ao converter '{resolved_filename}' para Markdown: {exc}"
            ) from exc

        pages = self._split_markdown_by_pages(raw_markdown)
        markdown_content = "\n\n".join(
            page.markdown_content for page in pages if page.markdown_content
        )

        doc_pages = getattr(conversion_result.document, "pages", None)
        page_count = len(doc_pages) if doc_pages is not None else len(pages)

        metadata = DocumentMetadata(
            filename=resolved_filename,
            file_size_bytes=resolved_size,
            page_count=page_count,
            char_count=len(markdown_content),
            word_count=len(markdown_content.split()),
            ocr_enabled=self._settings.docling_do_ocr,
        )

        return MarkdownConversionResponse(
            markdown_content=markdown_content,
            pages=pages,
            metadata=metadata,
        )