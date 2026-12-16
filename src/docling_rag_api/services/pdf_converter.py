from pathlib import Path

from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

from docling_rag_api.config.settings import Settings, get_settings
from docling_rag_api.models.document import DocumentMetadata, MarkdownConversionResponse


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
            markdown_content = conversion_result.document.export_to_markdown()
        except Exception as exc:
            raise PdfConversionError(
                f"Falha ao converter '{resolved_filename}' para Markdown: {exc}"
            ) from exc

        pages = getattr(conversion_result.document, "pages", None)
        page_count = len(pages) if pages is not None else None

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
            metadata=metadata,
        )