from functools import lru_cache

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status

from docling_rag_api.controllers.conversion_controller import (
    ConversionController,
    InvalidUploadError,
)
from docling_rag_api.models.document import ErrorResponse, MarkdownConversionResponse
from docling_rag_api.services.pdf_converter import PdfConversionError

router = APIRouter(prefix="/documents", tags=["Documents"])


@lru_cache
def get_conversion_controller() -> ConversionController:
    """Fornece uma instância compartilhada do controller de conversão."""
    return ConversionController()


@router.post(
    "/convert-to-markdown",
    response_model=MarkdownConversionResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_400_BAD_REQUEST: {
            "model": ErrorResponse,
            "description": "Arquivo inválido, vazio ou fora do limite de tamanho.",
        },
        status.HTTP_422_UNPROCESSABLE_ENTITY: {
            "model": ErrorResponse,
            "description": "Falha ao processar ou converter o PDF com o Docling.",
        },
    },
    summary="Converte um arquivo PDF em Markdown estruturado para RAG",
)
async def convert_pdf_to_markdown(
    file: UploadFile = File(..., description="Arquivo PDF a ser convertido em Markdown."),
    controller: ConversionController = Depends(get_conversion_controller),
) -> MarkdownConversionResponse:
    """Recebe um PDF via multipart/form-data e retorna o Markdown com metadados."""
    try:
        return await controller.process_pdf_upload(file=file)
    except InvalidUploadError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=ErrorResponse(
                detail=str(exc),
                error_code="INVALID_UPLOAD",
            ).model_dump(),
        ) from exc
    except PdfConversionError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=ErrorResponse(
                detail=str(exc),
                error_code="DOCLING_CONVERSION_FAILED",
            ).model_dump(),
        ) from exc