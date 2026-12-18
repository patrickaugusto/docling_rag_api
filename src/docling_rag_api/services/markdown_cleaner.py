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
    _SUMMARY_HEADING_PATTERN = re.compile(
        r"^#{1,6}\s*SUM[ÁA]RIO\b",
        flags=re.IGNORECASE,
    )
    _TOC_DOTTED_LINE_PATTERN = re.compile(
        r"(?:\.{3,}|…)\s*\d+\s*$"
    )
    _TOC_DOTTED_CELL_PATTERN = re.compile(
        r"(?:\.{3,}|…)\s*(?:\d+\s*)?$"
    )
    _ESCAPED_SIGNATURE_LINE_PATTERN = re.compile(r"^(?:[ \t]*\\_[ \t]*)+$")
    _UNESCAPED_SIGNATURE_LINE_PATTERN = re.compile(r"^(?:[ \t]*_[ \t]*){3,}$")
    _SIGNATURE_CAPTION_PATTERN = re.compile(
        r"^\((?:"
        r"Assinatura\b[^)]*"
        r"|Nome\s+(?:Leg[íi]vel|Completo)\b[^)]*"
        r"|Local\s+e\s+data\b[^)]*"
        r"|Carimbo(?:\s+e\s+Assinatura)?\b[^)]*"
        r"|(?:Vice-?[Pp]residente|Presidente|Diretor(?:a)?|Gerente|Superintendente|Coordenador(?:a)?|Respons[áa]vel|Colaborador(?:a)?|Testemunha(?:\s+\d+)?)\b[^().]{0,80}"
        r")\)\s*$",
        flags=re.IGNORECASE,
    )
    _TABLE_SEPARATOR_CELL_PATTERN = re.compile(r"^:?-{2,}:?$")
    _UNESCAPED_PIPE_PATTERN = re.compile(r"(?<!\\)\|")
    _HEADING_PATTERN = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
    _NUMBERED_SECTION_PATTERN = re.compile(r"^(\d+(?:\.\d+)+\.?|\d+\.)\s+")

    def __init__(self, config: CleanerConfig | None = None) -> None:
        self._config = config or CleanerConfig()

    def _is_table_row(self, line: str) -> bool:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            return False
        if stripped.endswith("\\|"):
            return False
        return len(self._UNESCAPED_PIPE_PATTERN.findall(stripped)) >= 2

    def _parse_table_cells(self, line: str) -> list[str]:
        inner = line.strip()[1:-1]
        return [cell.strip() for cell in self._UNESCAPED_PIPE_PATTERN.split(inner)]

    def _is_separator_row(self, cells: list[str]) -> bool:
        return bool(cells) and all(
            self._TABLE_SEPARATOR_CELL_PATTERN.match(cell.replace(" ", "")) for cell in cells
        )

    def _is_toc_dotted_line(self, stripped: str) -> bool:
        if not stripped or self._HEADING_PATTERN.match(stripped):
            return False
        if self._is_table_row(stripped):
            cells = self._parse_table_cells(stripped)
            if any(self._TOC_DOTTED_LINE_PATTERN.search(cell) for cell in cells):
                return True
            has_dotted_cell = any(self._TOC_DOTTED_CELL_PATTERN.search(cell) for cell in cells)
            has_page_num_cell = any(cell.isdigit() for cell in cells)
            return has_dotted_cell and has_page_num_cell
        return bool(self._TOC_DOTTED_LINE_PATTERN.search(stripped))

    def _is_signature_line(self, stripped: str) -> bool:
        return bool(
            self._ESCAPED_SIGNATURE_LINE_PATTERN.match(stripped)
            or self._UNESCAPED_SIGNATURE_LINE_PATTERN.match(stripped)
        )

    def _stage_remove_noise_and_summary(
        self,
        text: str,
        in_summary_block: bool = False,
    ) -> tuple[str, bool]:
        """Etapa 1: remove imagens, sumário (inclusive multi-página), TOC e assinaturas."""
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")

        if self._config.remove_images:
            normalized = re.sub(r"(?im)^[ \t]*<!--\s*image\s*-->[ \t]*\n?", "", normalized)
            normalized = self._IMAGE_COMMENT_PATTERN.sub("", normalized)

        output_lines: list[str] = []

        for line in normalized.split("\n"):
            stripped = line.strip()

            if self._config.remove_summary:
                if self._SUMMARY_HEADING_PATTERN.match(stripped):
                    in_summary_block = True
                    continue

                if in_summary_block:
                    if self._HEADING_PATTERN.match(stripped) and not self._is_toc_dotted_line(
                        stripped
                    ):
                        in_summary_block = False
                    else:
                        continue

                if self._is_toc_dotted_line(stripped):
                    continue

            if self._config.remove_signature_lines and self._is_signature_line(stripped):
                continue

            if self._config.remove_signature_captions and self._SIGNATURE_CAPTION_PATTERN.match(
                stripped
            ):
                continue

            output_lines.append(line)

        return "\n".join(output_lines), in_summary_block

    def _format_table_block(self, table_lines: list[str]) -> str:
        parsed_rows = [self._parse_table_cells(line) for line in table_lines]
        if not parsed_rows:
            return "\n".join(table_lines)

        if all(self._is_separator_row(cells) for cells in parsed_rows):
            return ""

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

    def _stage_normalize_tables(self, text: str) -> str:
        """Etapa 2: normaliza tabelas em modo compacto ou registro sem corromper estrutura."""
        if not self._config.normalize_tables:
            return text

        lines = text.split("\n")
        output: list[str] = []
        table_buffer: list[str] = []

        def flush_table() -> None:
            if table_buffer:
                formatted = self._format_table_block(table_buffer)
                if formatted:
                    output.append(formatted)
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
        depth = len(match.group(1).rstrip(".").split("."))
        return min(depth + 1, 6)

    def _stage_normalize_headings(self, text: str) -> str:
        """Etapa 3: ajusta subtítulos consecutivos (## -> ###) e hierarquia numérica de seções."""
        if not self._config.normalize_headings:
            return text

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
                    target_level = min(last_heading_level + 1, 4)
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

    def _stage_normalize_newlines(self, text: str) -> str:
        """Etapa 4: remove espaços à direita e limita quebras de linha consecutivas."""
        cleaned = "\n".join(line.rstrip() for line in text.split("\n"))
        limit = max(1, self._config.max_consecutive_newlines)
        newline_pattern = re.compile(r"\n{" + str(limit + 1) + r",}")
        cleaned = newline_pattern.sub("\n" * limit, cleaned)
        return cleaned.strip()

    def _clean_with_state(
        self,
        markdown: str,
        in_summary_block: bool = False,
    ) -> tuple[str, bool]:
        if not markdown:
            return "", in_summary_block

        text, next_summary_state = self._stage_remove_noise_and_summary(
            markdown,
            in_summary_block=in_summary_block,
        )
        text = self._stage_normalize_tables(text)
        text = self._stage_normalize_headings(text)
        text = self._stage_normalize_newlines(text)
        return text, next_summary_state

    def clean(self, markdown: str) -> str:
        """Aplica a sanitização no Markdown preservando marcações estruturais."""
        cleaned, _ = self._clean_with_state(markdown, in_summary_block=False)
        return cleaned

    def clean_pages(self, pages: list[DocumentPage]) -> tuple[list[DocumentPage], str]:
        """Sanitiza cada página individualmente e retorna (páginas_limpas, markdown_completo)."""
        cleaned_pages: list[DocumentPage] = []
        in_summary_block = False

        for page in pages:
            cleaned_content, in_summary_block = self._clean_with_state(
                page.markdown_content,
                in_summary_block=in_summary_block,
            )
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
        full_markdown = self._stage_normalize_newlines(full_markdown)
        return cleaned_pages, full_markdown