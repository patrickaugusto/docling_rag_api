import re
from dataclasses import dataclass

from docling_rag_api.models.chunking import ChunkContentType, ChunkMetadata, DocumentChunk
from docling_rag_api.models.document import DocumentPage


@dataclass(frozen=True)
class ChunkConfig:
    """Configurações para chunking híbrido por seção e página."""

    document_name: str = "documento"
    max_chars: int = 1400
    overlap_chars: int = 150
    strict_page_split: bool = False
    include_section_header: bool = True

    def __post_init__(self) -> None:
        if self.max_chars < 100:
            raise ValueError("'max_chars' deve ser maior ou igual a 100.")
        if self.overlap_chars < 0:
            raise ValueError("'overlap_chars' não pode ser negativo.")
        if self.overlap_chars >= self.max_chars:
            raise ValueError("'overlap_chars' deve ser menor que 'max_chars'.")


@dataclass(frozen=True)
class _ParsedBlock:
    page_number: int
    section_title: str
    section_path: str
    content_type: ChunkContentType
    text: str


@dataclass(frozen=True)
class _AtomicUnit:
    page_number: int
    content_type: ChunkContentType
    text: str
    separator: str = "\n\n"


class MarkdownChunker:
    """Segmenta Markdown sanitizado preservando hierarquia de seções, páginas e tabelas."""

    _HEADING_PATTERN = re.compile(r"^(#{1,6})[ \t]+(.+?)\s*$")
    _LIST_ITEM_PATTERN = re.compile(r"^(?:[-*+]\s+|\d+[.)]\s+|[a-zA-Z]\)\s+)")
    _TABLE_SEPARATOR_CELL_PATTERN = re.compile(r"^:?-{2,}:?$")
    _UNESCAPED_PIPE_PATTERN = re.compile(r"(?<!\\)\|")
    _RECORD_LINE_PATTERN = re.compile(r"^[^|\s][^|]*?:\s+.+?(?:\s+\|\s+[^|]+?:\s+.+)*$")
    _SENTENCE_SPLIT_PATTERN = re.compile(r"(?<=[.!?])\s+")

    def __init__(self, config: ChunkConfig | None = None) -> None:
        self._config = config or ChunkConfig()

    def _is_table_row(self, line: str) -> bool:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            return False
        if stripped.endswith("\\|"):
            return False
        return len(self._UNESCAPED_PIPE_PATTERN.findall(stripped)) >= 2

    def _is_record_row(self, line: str) -> bool:
        stripped = line.strip()
        if not stripped or self._HEADING_PATTERN.match(stripped) or self._LIST_ITEM_PATTERN.match(stripped):
            return False
        return " | " in stripped and bool(self._RECORD_LINE_PATTERN.match(stripped))

    def _is_separator_row(self, line: str) -> bool:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            return False
        cells = [c.strip() for c in self._UNESCAPED_PIPE_PATTERN.split(stripped[1:-1])]
        return bool(cells) and all(
            self._TABLE_SEPARATOR_CELL_PATTERN.match(cell.replace(" ", "")) for cell in cells
        )

    def _normalize_pages(
        self,
        pages: list[DocumentPage] | None,
        markdown_content: str,
    ) -> list[DocumentPage]:
        if pages:
            ordered = sorted(pages, key=lambda p: p.page_number)
            return [p for p in ordered if p.markdown_content.strip()]

        stripped = markdown_content.strip()
        if not stripped:
            return []

        return [
            DocumentPage(
                page_number=1,
                markdown_content=stripped,
                char_count=len(stripped),
                word_count=len(stripped.split()),
            )
        ]

    def _extract_blocks(self, pages: list[DocumentPage]) -> list[_ParsedBlock]:
        blocks: list[_ParsedBlock] = []
        heading_stack: list[tuple[int, str]] = []
        fallback_title = self._config.document_name.strip() or "documento"

        def current_section() -> tuple[str, str]:
            if not heading_stack:
                return fallback_title, fallback_title
            return heading_stack[-1][1], " > ".join(title for _, title in heading_stack)

        for page in pages:
            lines = page.markdown_content.replace("\r\n", "\n").replace("\r", "\n").split("\n")
            idx = 0
            total_lines = len(lines)

            while idx < total_lines:
                line = lines[idx]
                stripped = line.strip()

                if not stripped:
                    idx += 1
                    continue

                heading_match = self._HEADING_PATTERN.match(stripped)
                if heading_match:
                    level = len(heading_match.group(1))
                    title = heading_match.group(2).strip()
                    while heading_stack and heading_stack[-1][0] >= level:
                        heading_stack.pop()
                    heading_stack.append((level, title))
                    idx += 1
                    continue

                section_title, section_path = current_section()

                if self._is_table_row(line):
                    table_lines: list[str] = []
                    while idx < total_lines and self._is_table_row(lines[idx]):
                        table_lines.append(lines[idx].strip())
                        idx += 1
                    blocks.append(
                        _ParsedBlock(
                            page_number=page.page_number,
                            section_title=section_title,
                            section_path=section_path,
                            content_type=ChunkContentType.TABLE,
                            text="\n".join(table_lines),
                        )
                    )
                    continue

                if self._is_record_row(line):
                    record_lines: list[str] = []
                    while idx < total_lines and self._is_record_row(lines[idx]):
                        record_lines.append(lines[idx].strip())
                        idx += 1
                    blocks.append(
                        _ParsedBlock(
                            page_number=page.page_number,
                            section_title=section_title,
                            section_path=section_path,
                            content_type=ChunkContentType.TABLE,
                            text="\n".join(record_lines),
                        )
                    )
                    continue

                if self._LIST_ITEM_PATTERN.match(stripped):
                    list_lines: list[str] = []
                    while idx < total_lines:
                        cur = lines[idx]
                        cur_stripped = cur.strip()
                        if not cur_stripped:
                            break
                        if self._HEADING_PATTERN.match(cur_stripped) or self._is_table_row(cur):
                            break
                        if self._LIST_ITEM_PATTERN.match(cur_stripped) or cur.startswith(("  ", "\t")):
                            list_lines.append(cur.rstrip())
                            idx += 1
                        else:
                            break
                    blocks.append(
                        _ParsedBlock(
                            page_number=page.page_number,
                            section_title=section_title,
                            section_path=section_path,
                            content_type=ChunkContentType.LIST,
                            text="\n".join(list_lines),
                        )
                    )
                    continue

                para_lines: list[str] = []
                while idx < total_lines:
                    cur = lines[idx]
                    cur_stripped = cur.strip()
                    if (
                        not cur_stripped
                        or self._HEADING_PATTERN.match(cur_stripped)
                        or self._is_table_row(cur)
                        or self._is_record_row(cur)
                        or self._LIST_ITEM_PATTERN.match(cur_stripped)
                    ):
                        break
                    para_lines.append(cur_stripped)
                    idx += 1

                if para_lines:
                    blocks.append(
                        _ParsedBlock(
                            page_number=page.page_number,
                            section_title=section_title,
                            section_path=section_path,
                            content_type=ChunkContentType.TEXT,
                            text="\n".join(para_lines),
                        )
                    )

        return blocks

    def _split_oversized_text(self, text: str, max_len: int) -> list[str]:
        if len(text) <= max_len:
            return [text]

        sentences = self._SENTENCE_SPLIT_PATTERN.split(text)
        if len(sentences) > 1:
            parts: list[str] = []
            current = ""
            for sentence in sentences:
                if len(sentence) > max_len:
                    if current:
                        parts.append(current)
                        current = ""
                    parts.extend(self._split_by_words(sentence, max_len))
                    continue
                candidate = f"{current} {sentence}".strip() if current else sentence
                if len(candidate) <= max_len:
                    current = candidate
                else:
                    if current:
                        parts.append(current)
                    current = sentence
            if current:
                parts.append(current)
            return parts

        return self._split_by_words(text, max_len)

    def _split_by_words(self, text: str, max_len: int) -> list[str]:
        words = text.split()
        if not words:
            return [text[:max_len]]

        parts: list[str] = []
        current = ""
        for word in words:
            if len(word) > max_len:
                if current:
                    parts.append(current)
                    current = ""
                for start in range(0, len(word), max_len):
                    parts.append(word[start : start + max_len])
                continue

            candidate = f"{current} {word}".strip() if current else word
            if len(candidate) <= max_len:
                current = candidate
            else:
                parts.append(current)
                current = word

        if current:
            parts.append(current)
        return parts

    def _block_to_units(self, block: _ParsedBlock, max_len: int) -> list[_AtomicUnit]:
        if len(block.text) <= max_len:
            return [
                _AtomicUnit(
                    page_number=block.page_number,
                    content_type=block.content_type,
                    text=block.text,
                    separator="\n\n",
                )
            ]

        lines = block.text.split("\n")

        if block.content_type == ChunkContentType.TABLE:
            if len(lines) >= 2 and self._is_table_row(lines[0]) and self._is_separator_row(lines[1]):
                header = f"{lines[0]}\n{lines[1]}"
                data_rows = lines[2:]
                units: list[_AtomicUnit] = []
                current_rows: list[str] = []

                for row in data_rows:
                    candidate_rows = current_rows + [row]
                    candidate_text = f"{header}\n" + "\n".join(candidate_rows)
                    if len(candidate_text) <= max_len or not current_rows:
                        current_rows = candidate_rows
                    else:
                        units.append(
                            _AtomicUnit(
                                page_number=block.page_number,
                                content_type=ChunkContentType.TABLE,
                                text=f"{header}\n" + "\n".join(current_rows),
                                separator="\n\n",
                            )
                        )
                        current_rows = [row]

                if current_rows:
                    units.append(
                        _AtomicUnit(
                            page_number=block.page_number,
                            content_type=ChunkContentType.TABLE,
                            text=f"{header}\n" + "\n".join(current_rows),
                            separator="\n\n",
                        )
                    )
                return units

            return [
                _AtomicUnit(
                    page_number=block.page_number,
                    content_type=ChunkContentType.TABLE,
                    text=line,
                    separator="\n",
                )
                for line in lines
                if line.strip()
            ]

        if block.content_type == ChunkContentType.LIST:
            units = []
            for line in lines:
                for piece in self._split_oversized_text(line, max_len):
                    units.append(
                        _AtomicUnit(
                            page_number=block.page_number,
                            content_type=ChunkContentType.LIST,
                            text=piece,
                            separator="\n",
                        )
                    )
            return units

        return [
            _AtomicUnit(
                page_number=block.page_number,
                content_type=ChunkContentType.TEXT,
                text=piece,
                separator="\n\n",
            )
            for piece in self._split_oversized_text(block.text, max_len)
        ]

    def _join_units(self, units: list[_AtomicUnit]) -> str:
        if not units:
            return ""
        parts = [units[0].text]
        for prev, cur in zip(units, units[1:]):
            sep = "\n" if prev.content_type == cur.content_type == ChunkContentType.LIST or (
                prev.separator == "\n" and cur.separator == "\n"
            ) else "\n\n"
            parts.append(sep + cur.text)
        return "".join(parts)

    def _select_overlap_units(
        self,
        units: list[_AtomicUnit],
        next_unit: _AtomicUnit,
        max_len: int,
    ) -> list[_AtomicUnit]:
        if self._config.overlap_chars <= 0 or not units:
            return []

        overlap: list[_AtomicUnit] = []
        for unit in reversed(units):
            candidate = [unit, *overlap]
            overlap_text = self._join_units(candidate)
            if len(overlap_text) > self._config.overlap_chars:
                break
            with_next = self._join_units([*candidate, next_unit])
            if len(with_next) > max_len:
                break
            overlap = candidate
        return overlap

    def _group_blocks(self, blocks: list[_ParsedBlock]) -> list[list[_ParsedBlock]]:
        groups: list[list[_ParsedBlock]] = []
        for block in blocks:
            if not groups:
                groups.append([block])
                continue

            prev = groups[-1][-1]
            same_section = (
                prev.section_path == block.section_path
                and prev.section_title == block.section_title
            )
            same_page = prev.page_number == block.page_number

            if same_section and (not self._config.strict_page_split or same_page):
                groups[-1].append(block)
            else:
                groups.append([block])
        return groups

    def chunk(
        self,
        pages: list[DocumentPage] | None = None,
        markdown_content: str = "",
    ) -> list[DocumentChunk]:
        """Gera chunks híbridos por seção e página com rastreabilidade completa."""
        normalized_pages = self._normalize_pages(pages, markdown_content)
        if not normalized_pages:
            return []

        blocks = self._extract_blocks(normalized_pages)
        if not blocks:
            return []

        groups = self._group_blocks(blocks)
        chunks: list[DocumentChunk] = []
        document_name = self._config.document_name.strip() or "documento"

        for group in groups:
            section_title = group[0].section_title
            section_path = group[0].section_path
            header_prefix = (
                f"[{section_path}]\n\n"
                if self._config.include_section_header and section_path
                else ""
            )
            effective_max = max(50, self._config.max_chars - len(header_prefix))

            units: list[_AtomicUnit] = []
            for block in group:
                units.extend(self._block_to_units(block, effective_max))

            current_units: list[_AtomicUnit] = []
            for unit in units:
                if not current_units:
                    current_units = [unit]
                    continue

                candidate_text = self._join_units([*current_units, unit])
                if len(candidate_text) <= effective_max:
                    current_units.append(unit)
                    continue

                chunks.append(
                    self._build_chunk(
                        chunk_index=len(chunks),
                        document_name=document_name,
                        section_title=section_title,
                        section_path=section_path,
                        header_prefix=header_prefix,
                        units=current_units,
                    )
                )
                overlap = self._select_overlap_units(current_units, unit, effective_max)
                current_units = [*overlap, unit]

            if current_units:
                chunks.append(
                    self._build_chunk(
                        chunk_index=len(chunks),
                        document_name=document_name,
                        section_title=section_title,
                        section_path=section_path,
                        header_prefix=header_prefix,
                        units=current_units,
                    )
                )

        return chunks

    def _build_chunk(
        self,
        chunk_index: int,
        document_name: str,
        section_title: str,
        section_path: str,
        header_prefix: str,
        units: list[_AtomicUnit],
    ) -> DocumentChunk:
        body = self._join_units(units).strip()
        content = f"{header_prefix}{body}" if header_prefix else body
        pages = sorted({u.page_number for u in units})
        types = {u.content_type for u in units}
        content_type = next(iter(types)) if len(types) == 1 else ChunkContentType.MIXED

        return DocumentChunk(
            chunk_index=chunk_index,
            content=content,
            metadata=ChunkMetadata(
                document_name=document_name,
                section_title=section_title,
                section_path=section_path,
                page_number=pages[0],
                pages=pages,
                chunk_index=chunk_index,
                content_type=content_type,
                char_count=len(content),
                word_count=len(content.split()),
            ),
        )
