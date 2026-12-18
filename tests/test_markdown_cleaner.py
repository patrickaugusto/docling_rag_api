import unittest

from docling_rag_api.controllers.conversion_controller import ConversionController
from docling_rag_api.models.document import DocumentPage, MarkdownSanitizeRequest
from docling_rag_api.services.markdown_cleaner import CleanerConfig, MarkdownCleaner


class TestMarkdownCleaner(unittest.TestCase):
    def test_single_page_summary_removal_preserves_real_sections(self) -> None:
        raw = (
            "## SUMÁRIO\n\n"
            "1. INTRODUÇÃO ....... 4\n"
            "| 7. DAS DIRETRIZES ....... 12 |\n\n"
            "## 1. INTRODUÇÃO\n\n"
            "Esta política estabelece diretrizes corporativas.\n\n"
            "## 7. DAS DIRETRIZES...\n\n"
            "O cumprimento é obrigatório."
        )
        cleaner = MarkdownCleaner()
        cleaned = cleaner.clean(raw)

        self.assertNotIn("SUMÁRIO", cleaned)
        self.assertNotIn("....... 4", cleaned)
        self.assertNotIn("....... 12", cleaned)
        self.assertIn("## 1. INTRODUÇÃO", cleaned)
        self.assertIn("## 7. DAS DIRETRIZES...", cleaned)
        self.assertIn("O cumprimento é obrigatório.", cleaned)

    def test_multipage_summary_leak_and_isolated_toc_lines(self) -> None:
        pages = [
            DocumentPage(
                page_number=1,
                markdown_content="<!-- image -->\n\n## POLÍTICA DE SEGURANÇA",
                char_count=48,
                word_count=6,
            ),
            DocumentPage(
                page_number=2,
                markdown_content=(
                    "## SUMÁRIO\n\n"
                    "1. INTRODUÇÃO ....... 4\n"
                    "| 2. OBJETIVO ....... 5 |\n"
                    "| --- |"
                ),
                char_count=80,
                word_count=14,
            ),
            DocumentPage(
                page_number=3,
                markdown_content=(
                    "| 8. MEDIDAS DISCIPLINARES ....... 18 |\n"
                    "9. DISPOSIÇÕES FINAIS ....... 19\n\n"
                    "## 1. INTRODUÇÃO\n\n"
                    "Texto normativo válido."
                ),
                char_count=115,
                word_count=18,
            ),
        ]

        cleaner = MarkdownCleaner()
        cleaned_pages, full_markdown = cleaner.clean_pages(pages)

        self.assertEqual([p.page_number for p in cleaned_pages], [1, 2, 3])
        self.assertEqual(cleaned_pages[1].markdown_content, "")
        self.assertEqual(cleaned_pages[1].char_count, 0)
        self.assertEqual(cleaned_pages[1].word_count, 0)

        self.assertNotIn("MEDIDAS DISCIPLINARES", cleaned_pages[2].markdown_content)
        self.assertNotIn("DISPOSIÇÕES FINAIS", cleaned_pages[2].markdown_content)
        self.assertIn("## 1. INTRODUÇÃO", cleaned_pages[2].markdown_content)
        self.assertIn("Texto normativo válido.", full_markdown)

        # Isolated clean() call without ## SUMÁRIO header
        isolated = (
            "| 8. MEDIDAS DISCIPLINARES ....... 18 |\n"
            "| --- |\n"
            "9. DISPOSIÇÕES FINAIS ....... 19\n\n"
            "## 7. DAS DIRETRIZES...\n\n"
            "Regra válida."
        )
        cleaned_isolated = cleaner.clean(isolated)
        self.assertNotIn("MEDIDAS DISCIPLINARES", cleaned_isolated)
        self.assertNotIn("DISPOSIÇÕES FINAIS", cleaned_isolated)
        self.assertNotIn("| --- |", cleaned_isolated)
        self.assertIn("## 7. DAS DIRETRIZES...", cleaned_isolated)

    def test_signature_lines_and_captions_removal(self) -> None:
        raw = (
            "## 9. DISPOSIÇÕES FINAIS\n\n"
            "(Este parágrafo normativo explica as exceções aprovadas pela diretoria.)\n\n"
            "\\_\n"
            "___\n"
            "_____\n"
            "\\_\\_\\_\\_\\_\n"
            "(Vice-presidente Administrativo Financeiro)\n"
            "(Assinatura do Responsável)\n"
            "(Assinatura)\n"
            "(Nome Legível em letra de forma)\n"
            "(Local e data)"
        )
        cleaner = MarkdownCleaner()
        cleaned = cleaner.clean(raw)

        self.assertIn(
            "(Este parágrafo normativo explica as exceções aprovadas pela diretoria.)",
            cleaned,
        )
        self.assertNotIn("\\_", cleaned)
        self.assertNotIn("___", cleaned)
        self.assertNotIn("Vice-presidente Administrativo Financeiro", cleaned)
        self.assertNotIn("Assinatura", cleaned)
        self.assertNotIn("Nome Legível", cleaned)
        self.assertNotIn("Local e data", cleaned)

    def test_table_normalization_compact_and_records_with_escaped_pipes_and_empty_cells(self) -> None:
        raw = (
            "| Perfil   | Permissão \\| Escopo | Observação |\n"
            "| :--- | :---: | ---: |\n"
            "| Admin   | Leitura \\| Escrita |   |\n"
            "| Convidado |   | Acesso restrito |"
        )

        compact_cleaner = MarkdownCleaner(CleanerConfig(tables_as_records=False))
        compact = compact_cleaner.clean(raw)
        self.assertEqual(
            compact,
            "| Perfil | Permissão \\| Escopo | Observação |\n"
            "| --- | --- | --- |\n"
            "| Admin | Leitura \\| Escrita |  |\n"
            "| Convidado |  | Acesso restrito |",
        )

        record_cleaner = MarkdownCleaner(CleanerConfig(tables_as_records=True))
        records = record_cleaner.clean(raw)
        self.assertEqual(
            records,
            "Perfil: Admin | Permissão \\| Escopo: Leitura \\| Escrita\n"
            "Perfil: Convidado | Observação: Acesso restrito",
        )

    def test_heading_hierarchy_and_consecutive_promotion(self) -> None:
        raw = (
            "## Política Corporativa\n\n"
            "## Contexto Geral\n\n"
            "## Detalhamento\n\n"
            "## Limite Máximo\n\n"
            "Parágrafo introdutório.\n\n"
            "#### 7. DAS DIRETRIZES\n\n"
            "## 7.1. Controle de Acesso\n\n"
            "## 7.2.1. Gestão de Senhas"
        )
        cleaner = MarkdownCleaner()
        cleaned = cleaner.clean(raw)

        self.assertIn("## Política Corporativa", cleaned)
        self.assertIn("### Contexto Geral", cleaned)
        self.assertIn("#### Detalhamento", cleaned)
        self.assertIn("#### Limite Máximo", cleaned)
        self.assertIn("## 7. DAS DIRETRIZES", cleaned)
        self.assertIn("### 7.1. Controle de Acesso", cleaned)
        self.assertIn("#### 7.2.1. Gestão de Senhas", cleaned)

    def test_numbered_subheadings_after_body_text_are_normalized(self) -> None:
        raw = (
            "## 6. DAS RESPONSABILIDADES\n\n"
            "## 6.1. Alta Direção\n\n"
            "- Assegurar o cumprimento da PSI.\n"
            "- Promover a integração dos requisitos.\n\n"
            "## 6.2. Gerentes e Diretores\n\n"
            "- Conhecer a PSI.\n\n"
            "## 6.2.1. Equipes Técnicas\n\n"
            "Executar controles."
        )
        cleaner = MarkdownCleaner()
        cleaned = cleaner.clean(raw)

        self.assertIn("## 6. DAS RESPONSABILIDADES", cleaned)
        self.assertIn("### 6.1. Alta Direção", cleaned)
        self.assertIn("### 6.2. Gerentes e Diretores", cleaned)
        self.assertIn("#### 6.2.1. Equipes Técnicas", cleaned)

    def test_clean_pages_recounts_and_respects_max_consecutive_newlines(self) -> None:
        pages = [
            DocumentPage(
                page_number=1,
                markdown_content="## 1. INTRODUÇÃO\n\n\n\nTexto da página 1.   ",
                char_count=1,
                word_count=1,
            ),
            DocumentPage(
                page_number=2,
                markdown_content="## 2. OBJETIVO\n\n\n\nTexto da página 2.",
                char_count=1,
                word_count=1,
            ),
        ]

        cleaner = MarkdownCleaner(CleanerConfig(max_consecutive_newlines=1))
        cleaned_pages, full_markdown = cleaner.clean_pages(pages)

        self.assertNotIn("\n\n", cleaned_pages[0].markdown_content)
        self.assertNotIn("\n\n", full_markdown)
        self.assertEqual(cleaned_pages[0].char_count, len(cleaned_pages[0].markdown_content))
        self.assertEqual(cleaned_pages[0].word_count, len(cleaned_pages[0].markdown_content.split()))

    def test_controller_sanitize_markdown_contract(self) -> None:
        controller = ConversionController()
        payload = MarkdownSanitizeRequest(
            pages=[
                DocumentPage(
                    page_number=1,
                    markdown_content="## SUMÁRIO\n\n1. INTRO ....... 2",
                    char_count=30,
                    word_count=6,
                ),
                DocumentPage(
                    page_number=2,
                    markdown_content="## 1. INTRO\n\nConteúdo válido.",
                    char_count=29,
                    word_count=5,
                ),
            ]
        )
        response = controller.sanitize_markdown(payload)
        self.assertEqual(response.status.value, "success")
        self.assertEqual(response.markdown_content, "## 1. INTRO\n\nConteúdo válido.")
        self.assertEqual(response.char_count, len(response.markdown_content))
        self.assertEqual(response.word_count, len(response.markdown_content.split()))


if __name__ == "__main__":
    unittest.main()
