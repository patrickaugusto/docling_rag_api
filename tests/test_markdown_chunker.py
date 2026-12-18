import unittest

from fastapi import HTTPException

from docling_rag_api.controllers.conversion_controller import ConversionController
from docling_rag_api.models.chunking import ChunkContentType, ChunkMarkdownRequest
from docling_rag_api.models.document import DocumentPage
from docling_rag_api.services.chunker import ChunkConfig, MarkdownChunker


class TestMarkdownChunker(unittest.TestCase):
    def test_short_sections_preserve_section_path_and_page_number(self) -> None:
        pages = [
            DocumentPage(
                page_number=5,
                markdown_content=(
                    "## 7. DAS DIRETRIZES\n\n"
                    "### 7.1. Cuidados Gerais\n\n"
                    "O colaborador deve bloquear sua estação ao se ausentar."
                ),
                char_count=102,
                word_count=15,
            )
        ]

        chunker = MarkdownChunker(
            ChunkConfig(document_name="Política de Segurança da Informação")
        )
        chunks = chunker.chunk(pages=pages)

        self.assertEqual(len(chunks), 1)
        chunk = chunks[0]
        self.assertEqual(chunk.chunk_index, 0)
        self.assertEqual(chunk.metadata.document_name, "Política de Segurança da Informação")
        self.assertEqual(chunk.metadata.section_title, "7.1. Cuidados Gerais")
        self.assertEqual(
            chunk.metadata.section_path,
            "7. DAS DIRETRIZES > 7.1. Cuidados Gerais",
        )
        self.assertEqual(chunk.metadata.page_number, 5)
        self.assertEqual(chunk.metadata.pages, [5])
        self.assertEqual(chunk.metadata.content_type, ChunkContentType.TEXT)
        self.assertTrue(
            chunk.content.startswith("[7. DAS DIRETRIZES > 7.1. Cuidados Gerais]")
        )
        self.assertEqual(chunk.metadata.char_count, len(chunk.content))
        self.assertEqual(chunk.metadata.word_count, len(chunk.content.split()))

    def test_long_section_subchunking_with_overlap_without_mixing_sections(self) -> None:
        paragraphs = [
            f"Termo {i}: definição corporativa detalhada para controle de acesso e conformidade."
            for i in range(1, 7)
        ]
        pages = [
            DocumentPage(
                page_number=4,
                markdown_content=(
                    "## 4. DEFINIÇÕES\n\n"
                    + "\n\n".join(paragraphs)
                    + "\n\n## 5. APLICAÇÃO\n\nAplica-se a todos os colaboradores."
                ),
                char_count=600,
                word_count=90,
            )
        ]

        chunker = MarkdownChunker(
            ChunkConfig(
                document_name="PSI",
                max_chars=260,
                overlap_chars=90,
                include_section_header=True,
            )
        )
        chunks = chunker.chunk(pages=pages)

        def_chunks = [c for c in chunks if c.metadata.section_title == "4. DEFINIÇÕES"]
        app_chunks = [c for c in chunks if c.metadata.section_title == "5. APLICAÇÃO"]

        self.assertGreater(len(def_chunks), 1)
        self.assertEqual(len(app_chunks), 1)

        # Overlap must keep at least one shared term between consecutive chunks of the same section
        self.assertTrue(
            any(
                f"Termo {i}:" in def_chunks[0].content and f"Termo {i}:" in def_chunks[1].content
                for i in range(1, 7)
            )
        )
        # Overlap must never leak into the next section
        self.assertNotIn("Termo", app_chunks[0].content)
        for chunk in chunks:
            self.assertLessEqual(chunk.metadata.char_count, 260)

    def test_section_crossing_pages_and_strict_page_split(self) -> None:
        pages = [
            DocumentPage(
                page_number=16,
                markdown_content=(
                    "## 7. DAS DIRETRIZES\n\n"
                    "### 7.2. Uso de Senhas\n\n"
                    "As senhas devem ter no mínimo 12 caracteres."
                ),
                char_count=92,
                word_count=15,
            ),
            DocumentPage(
                page_number=17,
                markdown_content=(
                    "Não compartilhe credenciais com terceiros sob nenhuma hipótese."
                ),
                char_count=63,
                word_count=8,
            ),
        ]

        merged_chunker = MarkdownChunker(
            ChunkConfig(document_name="PSI", strict_page_split=False)
        )
        merged_chunks = merged_chunker.chunk(pages=pages)
        self.assertEqual(len(merged_chunks), 1)
        self.assertEqual(merged_chunks[0].metadata.page_number, 16)
        self.assertEqual(merged_chunks[0].metadata.pages, [16, 17])

        strict_chunker = MarkdownChunker(
            ChunkConfig(document_name="PSI", strict_page_split=True)
        )
        strict_chunks = strict_chunker.chunk(pages=pages)
        self.assertEqual(len(strict_chunks), 2)
        self.assertEqual(strict_chunks[0].metadata.page_number, 16)
        self.assertEqual(strict_chunks[0].metadata.pages, [16])
        self.assertEqual(strict_chunks[1].metadata.page_number, 17)
        self.assertEqual(strict_chunks[1].metadata.pages, [17])
        self.assertEqual(
            strict_chunks[1].metadata.section_path,
            "7. DAS DIRETRIZES > 7.2. Uso de Senhas",
        )

    def test_compact_table_and_records_table_chunking(self) -> None:
        compact_md = (
            "## 8. MATRIZ DE ACESSO\n\n"
            "| Perfil | Permissão | Escopo |\n"
            "| --- | --- | --- |\n"
            "| Admin | Total | Produção |\n"
            "| Analista | Leitura | Homologação |\n"
            "| Auditor | Leitura | Logs |"
        )
        compact_chunker = MarkdownChunker(
            ChunkConfig(
                document_name="PSI",
                max_chars=140,
                overlap_chars=0,
                include_section_header=False,
            )
        )
        compact_chunks = compact_chunker.chunk(markdown_content=compact_md)
        self.assertGreater(len(compact_chunks), 1)
        for chunk in compact_chunks:
            self.assertEqual(chunk.metadata.content_type, ChunkContentType.TABLE)
            self.assertIn("| Perfil | Permissão | Escopo |", chunk.content)

        records_md = (
            "## 8. MATRIZ DE ACESSO\n\n"
            "Perfil: Admin | Permissão: Total | Escopo: Produção\n"
            "Perfil: Analista | Permissão: Leitura | Escopo: Homologação"
        )
        records_chunker = MarkdownChunker(ChunkConfig(document_name="PSI"))
        records_chunks = records_chunker.chunk(markdown_content=records_md)
        self.assertEqual(len(records_chunks), 1)
        self.assertEqual(records_chunks[0].metadata.content_type, ChunkContentType.TABLE)

    def test_controller_chunk_markdown_contract_and_validation(self) -> None:
        controller = ConversionController()

        with self.assertRaises(HTTPException) as ctx:
            controller.chunk_markdown(ChunkMarkdownRequest(document_name="PSI"))
        self.assertEqual(ctx.exception.status_code, 400)

        response = controller.chunk_markdown(
            ChunkMarkdownRequest(
                document_name="Política de Segurança da Informação",
                pages=[
                    DocumentPage(
                        page_number=2,
                        markdown_content="## 1. OBJETIVO\n\nEstabelecer diretrizes de segurança.",
                        char_count=52,
                        word_count=7,
                    )
                ],
            )
        )
        self.assertEqual(response.status.value, "success")
        self.assertEqual(response.total_chunks, 1)
        self.assertEqual(response.chunks[0].metadata.page_number, 2)


if __name__ == "__main__":
    unittest.main()
