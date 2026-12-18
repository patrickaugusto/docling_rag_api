from fastapi import APIRouter, Depends, File, UploadFile, status

from docling_rag_api.controllers.conversion_controller import ConversionController
from docling_rag_api.models.chunking import ChunkMarkdownRequest, ChunkMarkdownResponse
from docling_rag_api.models.document import (
    ErrorResponse,
    MarkdownConversionResponse,
    MarkdownSanitizeRequest,
    MarkdownSanitizeResponse,
)

router = APIRouter(prefix="/documents", tags=["Documents"])


def get_conversion_controller() -> ConversionController:
    return ConversionController()


@router.post(
    "/convert-to-markdown",
    response_model=MarkdownConversionResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
        status.HTTP_413_REQUEST_ENTITY_TOO_LARGE: {"model": ErrorResponse},
        status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": ErrorResponse},
    },
    summary="Converte um arquivo PDF em Markdown estruturado",
)
async def convert_pdf_to_markdown(
    file: UploadFile = File(..., description="Arquivo PDF a ser convertido."),
    controller: ConversionController = Depends(get_conversion_controller),
) -> MarkdownConversionResponse:
    return await controller.convert_pdf(file)


@router.post(
    "/sanitize-markdown",
    response_model=MarkdownSanitizeResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
    },
    summary="Sanitiza Markdown e/ou páginas extraídas antes do chunking",
)
def sanitize_markdown(
    payload: MarkdownSanitizeRequest,
    controller: ConversionController = Depends(get_conversion_controller),
) -> MarkdownSanitizeResponse:
    return controller.sanitize_markdown(payload)


@router.post(
    "/chunk-markdown",
    response_model=ChunkMarkdownResponse,
    status_code=status.HTTP_200_OK,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
    },
    summary="Segmenta Markdown sanitizado em chunks híbridos por seção e página",
)
def chunk_markdown(
    payload: ChunkMarkdownRequest,
    controller: ConversionController = Depends(get_conversion_controller),
) -> ChunkMarkdownResponse:
    return controller.chunk_markdown(payload)