import re
from dataclasses import dataclass

from docling_rag_api.models.document import DocumentPage


@dataclass(frozen=True)
class CleanerConfig:
    """Configurações de sanitização do Markdown extraído pelo Docling."""

    remove_images: bool = True
    remove_summary: bool = True
    remove_signature_lines: bool = True
    remove_signature_captions: bool = True
    normalize_tables: bool = True
    tables_as_records: bool = False
    normalize_headings: bool = True
    max_consecutive_newlines: int = 2


class MarkdownCleaner:
    """Sanitiza o Markdown removendo ruídos visuais, sumário, assinaturas e ajustando tabelas."""

    _IMAGE_COMMENT_PATTERN = re.compile(r"<!--\s*image\s*-->", flags=re.IGNORECASE)
    _SUMMARY_BLOCK_PATTERN = re.compile(
        r"^##\s*SUM[ÁA]RIO\b.*?(?=^##\s+|\Z)",
        flags=re.IGNORECASE | re.MULTILINE | re.DOTALL,
    )
    _SIGNATURE_LINE_PATTERN = re.compile(
        r"^(?:[ \t]*(?:\\?_){5,}[ \t]*)+$",
        flags=re.MULTILINE,
    )
    _SIGNATURE_CAPTION_PATTERN = re.compile(
        r"^\((?:Assinatura(?:\s+do\s+Colaborador)?|Nome\s+Leg[íi]vel(?:\s+em\s+letra\s+de\s+forma)?|Local\s+e\s+data|Vice-presidente\s+Administrativo\s+Financeiro)\)\s*$",
        flags=re.IGNORECASE | re.MULTILINE,
    )
    _TABLE_SEPARATOR_CELL_PATTERN = re.compile(r"^:?-{2,}:?$")
    _HEADING_PATTERN = re.compile(r"^(#{2,6})[ \t]+(.+?)\s*$")
    _NUMBERED_SECTION_PATTERN = re.compile(r"^(\d+(?:\.\d+)*)\.?\s+")

    def __init__(self, config: CleanerConfig | None = None) -> None:
        self._config = config or CleanerConfig()

    def _is_table_row(self, line: str) -> bool:
        stripped = line.strip()
        return stripped.startswith("|") and stripped.endswith("|") and stripped.count("|") >= 2

    def _parse_table_cells(self, line: str) -> list[str]:
        inner = line.strip().strip("|")
        return [cell.strip() for cell in inner.split("|")]

    def _is_separator_row(self, cells: list[str]) -> bool:
        return bool(cells) and all(
            self._TABLE_SEPARATOR_CELL_PATTERN.match(cell.replace(" ", "")) for cell in cells
        )

    def _format_table_block(self, table_lines: list[str]) -> str:
        parsed_rows = [self._parse_table_cells(line) for line in table_lines]
        if not parsed_rows:
            return "\n".join(table_lines)

        if self._config.tables_as_records and len(parsed_rows) >= 2:
            headers = parsed_rows[0]
            data_start_idx = 2 if self._is_separator_row(parsed_rows[1]) else 1
            records: list[str] = []

            for row in parsed_rows[data_start_idx:]:
                if not any(row):
                    continue
                parts = [
                    f"{headers[i] if i < len(headers) and headers[i] else f'Coluna {i + 1}'}: {val}"
                    for i, val in enumerate(row)
                    if val
                ]
                if parts:
                    records.append(" | ".join(parts))

            return "\n".join(records)

        compact_lines: list[str] = []
        for idx, cells in enumerate(parsed_rows):
            if idx == 1 and self._is_separator_row(cells):
                compact_lines.append("| " + " | ".join("---" for _ in cells) + " |")
            else:
                compact_cells = [re.sub(r"\s{2,}", " ", cell) for cell in cells]
                compact_lines.append("| " + " | ".join(compact_cells) + " |")

        return "\n".join(compact_lines)

    def _apply_table_normalization(self, text: str) -> str:
        lines = text.split("\n")
        output: list[str] = []
        table_buffer: list[str] = []

        def flush_table() -> None:
            if table_buffer:
                output.append(self._format_table_block(table_buffer))
                table_buffer.clear()

        for line in lines:
            if self._is_table_row(line):
                table_buffer.append(line)
            else:
                flush_table()
                output.append(line)

        flush_table()
        return "\n".join(output)
    
    def _heading_level_from_numbering(self, title: str) -> int | None:
        """Infere nível Markdown a partir de numeração (ex.: '7.' -> 2, '7.1.' -> 3, '7.2.1.' -> 4)."""
        match = self._NUMBERED_SECTION_PATTERN.match(title.strip())
        if not match:
            return None
        depth = len(match.group(1).split("."))
        return min(depth + 1, 6)

    def _normalize_headings(self, text: str) -> str:
        """Ajusta subtítulos consecutivos (## -> ###) e hierarquia numérica de seções."""
        lines = text.split("\n")
        output: list[str] = []
        last_heading_level: int | None = None
        saw_only_blank_since_heading = False
        blank_count_since_heading = 0

        for line in lines:
            stripped = line.strip()
            heading_match = self._HEADING_PATTERN.match(stripped)

            if heading_match:
                hashes, title = heading_match.groups()
                current_level = len(hashes)
                numbered_level = self._heading_level_from_numbering(title)

                if numbered_level is not None:
                    target_level = numbered_level
                elif (
                    current_level == 2
                    and last_heading_level is not None
                    and saw_only_blank_since_heading
                    and blank_count_since_heading <= 2
                ):
                    # Regra pedida: após um título ##, o próximo ## vira ###
                    target_level = min(last_heading_level + 1, 6)
                else:
                    target_level = current_level

                output.append(f"{'#' * target_level} {title}")
                last_heading_level = target_level
                saw_only_blank_since_heading = True
                blank_count_since_heading = 0
                continue

            if stripped == "":
                if saw_only_blank_since_heading:
                    blank_count_since_heading += 1
            else:
                saw_only_blank_since_heading = False
                blank_count_since_heading = 0

            output.append(line)

        return "\n".join(output)

    def clean(self, markdown: str) -> str:
        """Aplica a sanitização no Markdown preservando marcações estruturais."""
        if not markdown:
            return ""

        text = markdown.replace("\r\n", "\n").replace("\r", "\n")

        if self._config.remove_summary:
            text = self._SUMMARY_BLOCK_PATTERN.sub("", text)

        if self._config.remove_images:
            text = re.sub(r"(?im)^[ \t]*<!--\s*image\s*-->[ \t]*\n?", "", text)
            text = self._IMAGE_COMMENT_PATTERN.sub("", text)

        if self._config.remove_signature_lines:
            text = self._SIGNATURE_LINE_PATTERN.sub("", text)

        if self._config.remove_signature_captions:
            text = self._SIGNATURE_CAPTION_PATTERN.sub("", text)

        if self._config.normalize_tables:
            text = self._apply_table_normalization(text)

        if self._config.normalize_headings: text = self._normalize_headings(text)
        
        text = "\n".join(line.rstrip() for line in text.split("\n"))

        limit = max(1, self._config.max_consecutive_newlines)
        newline_pattern = re.compile(r"\n{" + str(limit + 1) + r",}")
        text = newline_pattern.sub("\n" * limit, text)

        return text.strip()

    def clean_pages(self, pages: list[DocumentPage]) -> tuple[list[DocumentPage], str]:
        """Sanitiza cada página individualmente e retorna (páginas_limpas, markdown_completo)."""
        cleaned_pages: list[DocumentPage] = []

        for page in pages:
            cleaned_content = self.clean(page.markdown_content)
            cleaned_pages.append(
                DocumentPage(
                    page_number=page.page_number,
                    markdown_content=cleaned_content,
                    char_count=len(cleaned_content),
                    word_count=len(cleaned_content.split()),
                )
            )

        full_markdown = "\n\n".join(
            page.markdown_content for page in cleaned_pages if page.markdown_content
        )
        return cleaned_pages, full_markdown