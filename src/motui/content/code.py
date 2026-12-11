"""Code blocks with pluggable lightweight syntax highlighting."""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol, runtime_checkable

from ..core import (
    DEFAULT_THEME,
    Constraints,
    Measurement,
    Pos,
    Rect,
    Style,
    Theme,
    WrapMode,
)
from ..render import Line, Segment, action_at, fuse
from ..scene import Hit, LayoutBox, Node, PaintTarget

__all__ = [
    "Code",
    "Highlighter",
    "RegexHighlighter",
    "default_highlighter",
    "highlight",
]


@runtime_checkable
class Highlighter(Protocol):
    """Turn ``(code, language)`` into one styled line per logical code line."""

    def highlight(self, code: str, lang: str) -> list[Line]: ...


_NUMBER = r"(?<![\w.])(?:0[xXoObB][0-9a-fA-F]+|\d+(?:\.\d+)?)(?![\w.])"
_QUOTED = r'"(?:[^"\\\n]|\\.)*"|\'(?:[^\'\\\n]|\\.)*\''
_CPP_COMMENT = r"//.*"
_C_COMMENT = r"/\*.*?\*/"
_HASH_COMMENT = r"(?:(?<=\s)|(?<=^))#.*"


def _py_rules() -> list[tuple[str, str]]:
    keywords = (
        r"\b(?:False|None|True|and|as|assert|async|await|break|class|continue"
        r"|def|del|elif|else|except|finally|for|from|global|if|import|in|is"
        r"|lambda|nonlocal|not|or|pass|raise|return|try|while|with|yield)\b"
    )
    builtins = (
        r"\b(?:abs|all|any|bool|bytes|dict|enumerate|filter|float|format"
        r"|frozenset|getattr|hasattr|id|input|int|isinstance|iter|len|list"
        r"|map|max|min|next|object|open|ord|print|range|repr|reversed|round"
        r"|set|sorted|str|sum|super|tuple|type|vars|zip)\b"
    )
    return [
        (r"#.*", "comment"),
        (r'""".*?"""', "string"),
        (r"'''.*?'''", "string"),
        (
            r'(?:[rbfuRBFU]{0,2})"(?:[^"\\\n]|\\.)*"'
            r"|(?:[rbfuRBFU]{0,2})'(?:[^'\\\n]|\\.)*'",
            "string",
        ),
        (_NUMBER, "number"),
        (keywords, "keyword"),
        (builtins, "builtin"),
    ]


def _js_rules() -> list[tuple[str, str]]:
    keywords = (
        r"\b(?:async|await|break|case|catch|class|const|continue|default"
        r"|delete|do|else|export|extends|false|finally|for|from|function|if"
        r"|import|in|instanceof|let|new|null|of|return|static|super|switch"
        r"|this|throw|true|try|typeof|undefined|var|void|while|with|yield)\b"
    )
    builtins = (
        r"\b(?:Array|Boolean|console|Date|document|Error|fetch|JSON|Map"
        r"|Math|Number|Object|Promise|Reflect|RegExp|require|Set|String"
        r"|Symbol|window)\b"
    )
    return [
        (_CPP_COMMENT, "comment"),
        (_C_COMMENT, "comment"),
        (_QUOTED, "string"),
        (r"`(?:[^`\\]|\\.)*`", "string"),
        (_NUMBER, "number"),
        (keywords, "keyword"),
        (builtins, "builtin"),
    ]


def _bash_rules() -> list[tuple[str, str]]:
    return [
        (_HASH_COMMENT, "comment"),
        (_QUOTED, "string"),
        (_NUMBER, "number"),
        (
            r"\b(?:case|do|done|elif|else|esac|fi|for|function|if|in|select"
            r"|then|time|until|while)\b",
            "keyword",
        ),
        (
            r"\b(?:cd|echo|export|false|local|printf|pwd|read|return|set"
            r"|shift|source|true|type|unset|wait)\b",
            "builtin",
        ),
    ]


def _json_rules() -> list[tuple[str, str]]:
    return [
        (r'"(?:[^"\\\n]|\\.)*"(?=\s*:)', "keyword"),
        (r'"(?:[^"\\\n]|\\.)*"', "string"),
        (_NUMBER, "number"),
        (r"\b(?:true|false|null)\b", "keyword"),
    ]


def _rust_rules() -> list[tuple[str, str]]:
    return [
        (_CPP_COMMENT, "comment"),
        (_C_COMMENT, "comment"),
        (r'r#"[^"]*"#', "string"),
        (_QUOTED, "string"),
        (_NUMBER, "number"),
        (
            r"\b(?:as|async|await|break|const|continue|crate|dyn|else|enum"
            r"|extern|false|fn|for|if|impl|in|let|loop|match|mod|move|mut"
            r"|pub|ref|return|self|Self|static|struct|super|trait|true|type"
            r"|unsafe|use|where|while)\b",
            "keyword",
        ),
        (
            r"\b(?:Arc|Box|HashMap|HashSet|Option|Result|String|Vec|bool"
            r"|char|f32|f64|i32|i64|str|u32|u64|usize)\b",
            "builtin",
        ),
    ]


def _go_rules() -> list[tuple[str, str]]:
    return [
        (_CPP_COMMENT, "comment"),
        (_C_COMMENT, "comment"),
        (r"`[^`\n]*`", "string"),
        (_QUOTED, "string"),
        (_NUMBER, "number"),
        (
            r"\b(?:break|case|chan|const|continue|default|defer|else"
            r"|fallthrough|for|func|go|goto|if|import|interface|map|package"
            r"|range|return|select|struct|switch|type|var)\b",
            "keyword",
        ),
        (
            r"\b(?:append|bool|byte|cap|close|complex|copy|delete|error"
            r"|false|float32|float64|int|len|make|map|new|nil|panic|print"
            r"|println|real|recover|rune|string|true|uint|uint64)\b",
            "builtin",
        ),
    ]


def _c_rules() -> list[tuple[str, str]]:
    return [
        (_CPP_COMMENT, "comment"),
        (_C_COMMENT, "comment"),
        (r"^\s*#\s*\w+", "keyword"),
        (_QUOTED, "string"),
        (_NUMBER, "number"),
        (
            r"\b(?:auto|break|case|char|const|continue|default|do|double"
            r"|else|enum|extern|float|for|goto|if|inline|int|long|register"
            r"|restrict|return|short|signed|sizeof|static|struct|switch"
            r"|typedef|union|unsigned|void|volatile|while)\b",
            "keyword",
        ),
        (
            r"\b(?:bool|calloc|fclose|fopen|free|malloc|memcpy|memset"
            r"|printf|size_t|strlen)\b",
            "builtin",
        ),
    ]


def _markup_rules() -> list[tuple[str, str]]:
    return [
        (r"<!--.*?-->", "comment"),
        (r"(?i)<!DOCTYPE[^>]*>", "comment"),
        (r"</?[A-Za-z][\w:.-]*", "keyword"),
        (r"[A-Za-z_:][\w:.-]*(?=\s*=)", "builtin"),
        (r'"[^"\n]*"', "string"),
        (r"'[^'\n]*'", "string"),
    ]


def _sql_rules() -> list[tuple[str, str]]:
    return [
        (r"--[^\n]*", "comment"),
        (r"/\*.*?\*/", "comment"),
        (r"'(?:[^'\n]|'')*'", "string"),
        (r'"[^"\n]*"', "string"),
        (_NUMBER, "number"),
        (
            r"(?i)\b(?:and|as|asc|between|by|case|create|delete|desc"
            r"|distinct|drop|else|end|exists|from|group|having|in|insert"
            r"|into|is|join|left|like|limit|not|null|on|or|order|outer"
            r"|primary|references|right|select|set|table|then|union|update"
            r"|values|view|when|where|with)\b",
            "keyword",
        ),
    ]


_BUILTIN_LANGUAGES: dict[str, list[tuple[str, str]]] = {
    "python": _py_rules(),
    "py": _py_rules(),
    "javascript": _js_rules(),
    "js": _js_rules(),
    "typescript": [
        *_js_rules(),
        (
            r"\b(?:abstract|declare|implements|infer|interface|keyof"
            r"|namespace|private|protected|public|readonly|type)\b",
            "keyword",
        ),
    ],
    "ts": [
        *_js_rules(),
        (
            r"\b(?:abstract|declare|implements|infer|interface|keyof"
            r"|namespace|private|protected|public|readonly|type)\b",
            "keyword",
        ),
    ],
    "bash": _bash_rules(),
    "sh": _bash_rules(),
    "shell": _bash_rules(),
    "json": _json_rules(),
    "yaml": [
        (_HASH_COMMENT, "comment"),
        (_QUOTED, "string"),
        (r"^\s*-?\s*[\w.-]+(?=\s*:)", "keyword"),
        (_NUMBER, "number"),
        (r"(?i)\b(?:true|false|null|yes|no)\b", "keyword"),
    ],
    "yml": [
        (_HASH_COMMENT, "comment"),
        (_QUOTED, "string"),
        (r"^\s*-?\s*[\w.-]+(?=\s*:)", "keyword"),
        (_NUMBER, "number"),
    ],
    "toml": [
        (r"#.*", "comment"),
        (r"^\s*\[.*\]\s*$", "keyword"),
        (_QUOTED, "string"),
        (r"^\s*[\w.-]+(?=\s*=)", "keyword"),
        (_NUMBER, "number"),
    ],
    "rust": _rust_rules(),
    "rs": _rust_rules(),
    "go": _go_rules(),
    "golang": _go_rules(),
    "c": _c_rules(),
    "cpp": [
        *_c_rules(),
        (
            r"\b(?:catch|class|constexpr|delete|explicit|friend|mutable"
            r"|namespace|new|noexcept|nullptr|operator|override|private"
            r"|protected|public|template|this|throw|try|typename|using"
            r"|virtual)\b",
            "keyword",
        ),
    ],
    "c++": _c_rules(),
    "html": _markup_rules(),
    "xml": _markup_rules(),
    "css": [
        (r"/\*.*?\*/", "comment"),
        (r"@[\w-]+", "keyword"),
        (r"[-a-zA-Z]+(?=\s*:)", "builtin"),
        (r"#[0-9a-fA-F]{3,8}\b", "number"),
        (_NUMBER, "number"),
    ],
    "sql": _sql_rules(),
    "markdown": [
        (r"^#{1,6} .*", "keyword"),
        (r"`[^`\n]*`", "string"),
        (r"\*\*[^*\n]+\*\*", "builtin"),
        (r"\*[^*\n]+\*", "builtin"),
    ],
    "md": [
        (r"^#{1,6} .*", "keyword"),
        (r"`[^`\n]*`", "string"),
        (r"\*\*[^*\n]+\*\*", "builtin"),
    ],
    "diff": [
        (r"^@@.*@@", "keyword"),
        (r"^\+\+\+.*$", "builtin"),
        (r"^---.*$", "builtin"),
        (r"^\+.*$", "string"),
        (r"^-.*$", "comment"),
        (r"^ .*", "comment"),
    ],
}


def _normalize_lang(lang: str) -> str:
    tag = lang.strip().lower()
    return tag.split()[0] if tag else ""


def _token_styles(theme: Theme) -> dict[str, Style]:
    return {
        "comment": theme.syntax.comment,
        "keyword": theme.syntax.keyword,
        "string": theme.syntax.string,
        "number": theme.syntax.number,
        "builtin": theme.syntax.builtin,
    }


def _resolve_style(key: str | Style, styles: Mapping[str, Style]) -> Style:
    if isinstance(key, Style):
        return key
    try:
        return styles[key]
    except KeyError:
        raise ValueError(f"unknown syntax token {key!r}") from None


def _highlight_line(
    text: str, rules: Sequence[tuple[re.Pattern[str], Style]], plain: Style
) -> Line:
    runs: list[Segment] = []
    plain_from = 0
    pos = 0
    while pos < len(text):
        for pattern, style in rules:
            matched = pattern.match(text, pos)
            if matched is None or matched.end() <= pos:
                continue
            if pos > plain_from:
                runs.append(Segment(text[plain_from:pos], plain))
            runs.append(Segment(matched.group(0), style))
            pos = matched.end()
            plain_from = pos
            break
        else:
            pos += 1
    if plain_from < len(text):
        runs.append(Segment(text[plain_from:], plain))
    return Line(fuse(runs))


class RegexHighlighter:
    """A small ordered-regex highlighter with a bounded per-line memo."""

    def __init__(
        self,
        *,
        theme: Theme | None = None,
        languages: Mapping[str, Sequence[tuple[str, str | Style]]] | None = None,
    ) -> None:
        self._theme = theme or DEFAULT_THEME
        self._plain = self._theme.content.code
        styles = _token_styles(self._theme)
        table: dict[str, Sequence[tuple[str, str | Style]]] = dict(_BUILTIN_LANGUAGES)
        if languages:
            table.update(
                {_normalize_lang(name): rules for name, rules in languages.items()}
            )
        self._languages: dict[str, list[tuple[re.Pattern[str], Style]]] = {
            name: [
                (re.compile(pattern), _resolve_style(key, styles))
                for pattern, key in rules
            ]
            for name, rules in table.items()
        }
        self._memo: dict[tuple[str, str], Line] = {}

    def highlight(self, code: str, lang: str) -> list[Line]:
        """Highlight one logical line at a time; unknown languages stay plain."""
        tag = _normalize_lang(lang)
        rules = self._languages.get(tag)
        out: list[Line] = []
        for raw in code.splitlines() or [""]:
            key = (raw, tag)
            line = self._memo.get(key)
            if line is None:
                line = (
                    Line.from_text(raw, self._plain)
                    if rules is None
                    else _highlight_line(raw, rules, self._plain)
                )
                if len(self._memo) >= 4096:
                    self._memo.clear()
                self._memo[key] = line
            out.append(line)
        return out


_default_instance: RegexHighlighter | None = None


def default_highlighter() -> RegexHighlighter:
    """Return the shared default-theme highlighter."""
    global _default_instance
    if _default_instance is None:
        _default_instance = RegexHighlighter()
    return _default_instance


def highlight(
    code: str,
    lang: str,
    *,
    highlighter: Highlighter | None = None,
    theme: Theme | None = None,
) -> list[Line]:
    """Highlight ``code`` with an explicit engine or a theme-bound default."""
    if highlighter is not None:
        return highlighter.highlight(code, lang)
    if theme is None:
        return default_highlighter().highlight(code, lang)
    return RegexHighlighter(theme=theme).highlight(code, lang)


def _wrap_mode(value: WrapMode | str) -> WrapMode:
    return value if isinstance(value, WrapMode) else WrapMode(value)


class Code:
    """A code block with optional line numbers, wrapping, and syntax roles."""

    def __init__(
        self,
        text: str,
        *,
        language: str = "",
        line_numbers: bool = True,
        wrap: WrapMode | str = WrapMode.CLIP,
        highlighter: Highlighter | None = None,
        on_action: Callable[[str], None] | None = None,
        theme: Theme | None = None,
    ) -> None:
        self._text = text
        self._language = language
        self._line_numbers = bool(line_numbers)
        self._wrap = _wrap_mode(wrap)
        self._highlighter = highlighter
        self._on_action = on_action
        self._theme = theme
        self._default_engine: RegexHighlighter | None = None
        self._default_theme: Theme | None = None
        self._retained_rows: tuple[Line, ...] = ()
        self._retained_width = 0
        self._rows_key: tuple[object, ...] | None = None
        self.node = Node()

    @property
    def text(self) -> str:
        return self._text

    @text.setter
    def text(self, value: str) -> None:
        self._text = value
        self._rows_key = None
        self.node.mark_dirty()

    @property
    def language(self) -> str:
        return self._language

    @language.setter
    def language(self, value: str) -> None:
        self._language = value
        self._rows_key = None
        self.node.mark_dirty()

    @property
    def line_numbers(self) -> bool:
        return self._line_numbers

    @line_numbers.setter
    def line_numbers(self, value: bool) -> None:
        self._line_numbers = bool(value)
        self._rows_key = None
        self.node.mark_dirty()

    @property
    def wrap(self) -> WrapMode:
        return self._wrap

    @wrap.setter
    def wrap(self, value: WrapMode | str) -> None:
        self._wrap = _wrap_mode(value)
        self._rows_key = None
        self.node.mark_dirty()

    @property
    def highlighter(self) -> Highlighter | None:
        return self._highlighter

    @highlighter.setter
    def highlighter(self, value: Highlighter | None) -> None:
        self._highlighter = value
        self._rows_key = None
        self.node.mark_dirty()

    @property
    def theme(self) -> Theme | None:
        return self._theme

    @theme.setter
    def theme(self, value: Theme | None) -> None:
        self._theme = value
        self._rows_key = None
        self.node.mark_dirty()

    def _theme_value(self) -> Theme:
        return self._theme or DEFAULT_THEME

    def _engine(self) -> Highlighter:
        if self._highlighter is not None:
            return self._highlighter
        theme = self._theme_value()
        if self._default_engine is None or self._default_theme != theme:
            self._default_engine = RegexHighlighter(theme=theme)
            self._default_theme = theme
        return self._default_engine

    def _rows(self, width: int) -> tuple[Line, ...]:
        theme = self._theme_value()
        engine = self._engine()
        key = (
            self._text,
            self._language,
            self._line_numbers,
            self._wrap,
            width,
            theme,
            id(engine),
        )
        if self._rows_key == key:
            return self._retained_rows
        lines = engine.highlight(self._text, self._language)
        digits = len(str(max(1, len(lines))))
        prefix_width = digits + 1 if self.line_numbers else 0
        budget = max(0, width - prefix_width)
        out: list[Line] = []
        for index, line in enumerate(lines):
            wrapped = [Line()] if budget <= 0 else line.reflow(self._wrap, budget)
            for row_index, row in enumerate(wrapped):
                if self.line_numbers and row_index == 0:
                    prefix = Segment(f"{index + 1:>{digits}} ", theme.text.muted)
                    rendered = Line((prefix, *row.segments))
                else:
                    indent = Segment(" " * prefix_width, theme.text.muted)
                    rendered = Line((indent, *row.segments))
                if self._wrap is not WrapMode.OVERFLOW:
                    rendered = rendered.cut_width(width)
                out.append(rendered)
        self._retained_rows = tuple(out)
        self._retained_width = width
        self._rows_key = key
        return self._retained_rows

    def measure(self, constraints: Constraints) -> Measurement:
        rows = self._rows(constraints.max_width)
        height = len(rows)
        if constraints.max_height is not None:
            height = min(height, constraints.max_height)
        width = max((row.width for row in rows), default=0)
        return Measurement(width=min(width, constraints.max_width), height=height).constrain(
            constraints
        )

    def arrange(self, rect: Rect, constraints: Constraints) -> LayoutBox:
        return LayoutBox(self, rect, rect, rect, version=self.node.version)

    def paint(self, box: LayoutBox, canvas: PaintTarget) -> None:
        for y, row in enumerate(self._rows(box.rect.width)[: box.rect.height]):
            x = box.rect.x
            for segment in row.segments:
                if x >= box.rect.right:
                    break
                canvas.write(
                    Pos(x=x, y=box.rect.y + y),
                    segment.text,
                    segment.style,
                    link=segment.link,
                    action=segment.action,
                )
                x += segment.width

    def on_action(self, action: str) -> bool:
        """Invoke the optional action handler; return whether it was handled."""
        if self._on_action is None:
            return False
        self._on_action(action)
        return True

    def on_click(self, pos: Pos) -> bool:
        """Resolve a local click against the retained highlighted rows."""
        if not 0 <= pos.y < len(self._retained_rows):
            return False
        hit = action_at(self._retained_rows[pos.y], pos.x)
        return self.on_action(hit[0]) if hit is not None else False

    def hit_test(self, box: LayoutBox, pos: Pos) -> Hit | None:
        if not box.rect.contains(pos):
            return None
        row = pos.y - box.rect.y
        rows = self._rows(box.rect.width)
        if not 0 <= row < len(rows):
            return None
        if action_at(rows[row], pos.x - box.rect.x) is None:
            return None
        return Hit(self, box, pos)

    def __repr__(self) -> str:
        return f"Code({self._text!r}, language={self._language!r})"
