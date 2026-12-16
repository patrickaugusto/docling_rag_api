from pathlib import Path
from uuid import uuid4

from fastapi import UploadFile

from docling_rag_api.config.settings import Settings, get_settings
from docling_rag_api.models.document import MarkdownConversionResponse
from docling_rag_api.services.pdf_converter import PdfConverterService


class InvalidUploadError(Exception):
    """Erro lançado quando o arquivo enviado não atende às regras de upload."""


class ConversionController:
    """Coordena o fluxo de conversão de PDF para Markdown."""

    def __init__(
        self,
        converter_service: PdfConverterService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._converter_service = converter_service or PdfConverterService(
            settings=self._settings
        )

    async def process_pdf_upload(self, file: UploadFile) -> MarkdownConversionResponse:
        """Valida o upload, converte o PDF em Markdown e remove o arquivo temporário."""
        original_filename = file.filename or "documento.pdf"
        extension = Path(original_filename).suffix.lower()

        if extension not in self._settings.allowed_extensions:
            allowed = ", ".join(self._settings.allowed_extensions)
            raise InvalidUploadError(
                f"Formato não suportado ('{extension or 'sem extensão'}'). "
                f"Formatos permitidos: {allowed}."
            )

        self._settings.temp_dir.mkdir(parents=True, exist_ok=True)
        temp_file_path = self._settings.temp_dir / f"{uuid4()}_{Path(original_filename).name}"

        total_bytes = 0
        max_bytes = self._settings.max_upload_size_bytes

        try:
            with temp_file_path.open("wb") as buffer:
                while chunk := await file.read(1024 * 1024):
                    total_bytes += len(chunk)
                    if total_bytes > max_bytes:
                        raise InvalidUploadError(
                            f"Arquivo excede o limite máximo de "
                            f"{self._settings.max_upload_size_mb} MB."
                        )
                    buffer.write(chunk)

            if total_bytes == 0:
                raise InvalidUploadError("O arquivo PDF enviado está vazio.")

            return self._converter_service.convert_pdf_to_markdown(
                file_path=temp_file_path,
                original_filename=original_filename,
                file_size_bytes=total_bytes,
            )
        finally:
            if temp_file_path.exists():
                temp_file_path.unlink(missing_ok=True)