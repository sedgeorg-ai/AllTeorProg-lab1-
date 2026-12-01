"""Анализ и преобразование учебных модулей Python."""

import ast
import io
import keyword
import re
import tokenize
from statistics import mean


NAME_PATTERNS = {
    "snake_case": re.compile(r"_*[a-z][a-z0-9]*(?:_[a-z0-9]+)*_*"),
    "UPPER_CASE": re.compile(r"_*[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)*_*"),
    "camelCase": re.compile(r"[a-z][a-z0-9]*[A-Z][A-Za-z0-9]*"),
    "PascalCase": re.compile(r"[A-Z][A-Za-z0-9]*"),
}
KIND_STYLE = {
    "variable": "snake_case",
    "function": "snake_case",
    "class": "PascalCase",
    "constant": "UPPER_CASE",
}
DEFINITIONS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
FUNCTIONS = (ast.FunctionDef, ast.AsyncFunctionDef)
IMPORTS = (ast.Import, ast.ImportFrom)


def _naming_style(name):
    for style, pattern in NAME_PATTERNS.items():
        if pattern.fullmatch(name):
            return style
    return "unknown"


def check_naming_style(names: list[str]) -> dict[str, str]:
    return {name: _naming_style(name) for name in names}


def is_valid_python_identifier(name: str, kind: str) -> bool:
    style = KIND_STYLE.get(kind)
    return (style is not None and name.isidentifier() and not keyword.iskeyword(name)
            and NAME_PATTERNS[style].fullmatch(name) is not None)


def to_pep8_name(name: str, kind: str) -> str:
    style = KIND_STYLE[kind]
    separated = re.sub(r"([A-Z])([A-Z][a-z])", r"\1_\2", name)
    separated = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", separated)
    words = re.findall(r"[a-z0-9]+", separated.lower()) or ["item"]
    if words[0][0].isdigit():
        words.insert(0, "item")
    if style == "PascalCase":
        return "".join(word.capitalize() for word in words)
    joined = "_".join(words)
    if style == "UPPER_CASE":
        return joined.upper()
    return joined + "_" if keyword.iskeyword(joined) else joined


def check_indentation(code: str, indent_size: int = 4) -> list[str]:
    if indent_size < 1:
        raise ValueError("Ширина отступа должна быть положительной")
    issues = []
    for number, line in enumerate(code.splitlines(), 1):
        content = line.lstrip(" \t")
        if not content:
            continue
        margin = line[:len(line) - len(content)]
        if "\t" in margin:
            issue = "смешаны табуляция и пробелы" if " " in margin else "используется табуляция"
        elif len(margin) % indent_size:
            issue = f"отступ {len(margin)} не кратен {indent_size}"
        else:
            continue
        issues.append(f"Строка {number}: {issue}")
    return issues


def find_magic_numbers(code: str) -> list[tuple[int, int]]:
    class Numbers(ast.NodeVisitor):
        def __init__(self):
            self.items = []

        def record(self, node, value):
            if value not in (-1, 0, 1):
                self.items.append((node.lineno, node.col_offset, value))

        def visit_UnaryOp(self, node):
            operand = node.operand
            if (isinstance(node.op, (ast.USub, ast.UAdd))
                    and isinstance(operand, ast.Constant) and type(operand.value) is int):
                sign = -1 if isinstance(node.op, ast.USub) else 1
                self.record(node, sign * operand.value)
            else:
                self.generic_visit(node)

        def visit_Constant(self, node):
            if type(node.value) is int:
                self.record(node, node.value)

    visitor = Numbers()
    visitor.visit(ast.parse(code))
    return [(line, value) for line, _, value in sorted(visitor.items)]


def extract_module_structure(code: str) -> dict:
    imports, constants, functions, classes = [], [], [], []
    for node in ast.parse(code).body:
        if isinstance(node, ast.Import):
            imports.extend(item.name for item in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append("." * node.level + (node.module or ""))
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                for item in ast.walk(target):
                    if (isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store)
                            and is_valid_python_identifier(item.id, "constant")):
                        constants.append(item.id)
        elif isinstance(node, FUNCTIONS):
            functions.append(node.name)
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
    return {"imports": imports, "constants": constants,
            "functions": functions, "classes": classes}


def check_docstrings(code: str) -> dict[str, bool]:
    entries = {}

    def visit(node, parents=""):
        if isinstance(node, DEFINITIONS):
            parents += node.name
            entries[parents] = ast.get_docstring(node) is not None
            parents += "."
        for child in ast.iter_child_nodes(node):
            visit(child, parents)

    visit(ast.parse(code))
    return entries


def generate_module_template(module_name: str, functions: list[str], classes: list[str]) -> str:
    header = f"# Модуль {module_name.splitlines()[0] if module_name.splitlines() else ''}"
    blocks = [header + '\nfrom typing import Any\n\n__version__ = "0.1.0"']
    for declaration, names in (("class", classes), ("def", functions)):
        for name in names:
            if not name.isidentifier() or keyword.iskeyword(name):
                raise ValueError(f"Недопустимое имя: {name}")
            suffix = "() -> Any" if declaration == "def" else ""
            blocks.append(f'{declaration} {name}{suffix}:\n    """Заготовка {name}."""\n    pass')
    return "\n\n\n".join(blocks) + "\n"


def add_main_guard(code: str, main_function: str = "main") -> str:
    if not main_function.isidentifier() or keyword.iskeyword(main_function):
        raise ValueError("Укажите имя функции")
    for node in ast.parse(code).body:
        if not isinstance(node, ast.If):
            continue
        test = node.test
        if isinstance(test, ast.Compare) and len(test.ops) == 1 and isinstance(test.ops[0], ast.Eq):
            operands = (test.left, test.comparators[0])
            if (any(isinstance(part, ast.Name) and part.id == "__name__" for part in operands)
                    and any(isinstance(part, ast.Constant) and part.value == "__main__"
                            for part in operands)):
                return code
    guard = f'if __name__ == "__main__":\n    {main_function}()\n'
    return "\n\n\n".join(part for part in (code.rstrip(), guard) if part)


def line_length_stats(code: str, max_length: int = 79) -> dict:
    sizes = tuple(map(len, code.splitlines()))
    return dict(total_lines=len(sizes),
                lines_over_max=sum(size > max_length for size in sizes),
                max_line_length=max(sizes, default=0),
                average_line_length=round(mean(sizes), 2) if sizes else 0)


def check_imports_order(code: str) -> list[str]:
    statements = ast.parse(code).body
    first_definition = next((node.lineno for node in statements if isinstance(node, DEFINITIONS)), None)
    if first_definition is None:
        return []
    return [f"Строка {node.lineno}: импорт расположен после определения"
            for node in statements if isinstance(node, IMPORTS) and node.lineno >= first_definition]


def _tokens(code):
    return tokenize.generate_tokens(io.StringIO(code).readline)


def max_nesting_level(code: str) -> int:
    depth = maximum = 0
    for token in _tokens(code):
        if token.type == tokenize.INDENT:
            depth += 1
            maximum = max(maximum, depth)
        elif token.type == tokenize.DEDENT:
            depth -= 1
    return maximum


def _formatting_tokens(line):
    string_depth = 0
    for item in _tokens(line):
        token_name = tokenize.tok_name[item.type]
        if token_name in {"FSTRING_START", "TSTRING_START"}:
            if string_depth == 0:
                string_start = item
            string_depth += 1
        elif token_name in {"FSTRING_END", "TSTRING_END"}:
            string_depth -= 1
            if string_depth == 0:
                yield tokenize.TokenInfo(tokenize.STRING, "", string_start.start, item.end, line)
        elif string_depth == 0:
            yield item


def fix_spaces_around_operators(line: str) -> str:
    operators = set("= += -= *= /= //= %= **= == != <= >= < > + - * / // % **".split())
    structural = {"(", "[", "{", ",", ":", "="}
    ignored = {tokenize.INDENT, tokenize.DEDENT, tokenize.NEWLINE, tokenize.NL, tokenize.ENDMARKER}
    try:
        tokens = [token for token in _formatting_tokens(line) if token.type not in ignored]
    except (tokenize.TokenError, IndentationError):
        return line

    brackets = []
    spaces = {}
    for index, item in enumerate(tokens):
        if item.type != tokenize.OP:
            continue
        symbol = item.string
        previous = tokens[index - 1] if index else None
        following = tokens[index + 1] if index + 1 < len(tokens) else None
        if symbol in {"(", "[", "{"}:
            brackets.append(symbol)
        elif symbol in {")", "]", "}"} and brackets:
            brackets.pop()
        if symbol not in operators or following is None or following.type == tokenize.COMMENT:
            continue
        unary = (symbol in {"+", "-", "*", "**"}
                 and (previous is None or previous.string in operators | structural
                      or keyword.iskeyword(previous.string)))
        if unary:
            continue
        if symbol == "=" and brackets and brackets[-1] == "(":
            continue
        if previous is not None and previous.string not in {"(", "[", "{"}:
            spaces[previous.end[1], item.start[1]] = " "
        spaces[item.end[1], following.start[1]] = " "
    for (start, end), replacement in sorted(spaces.items(), reverse=True):
        line = line[:start] + replacement + line[end:]
    return line


def analyze_comments(code: str) -> dict:
    comments = {item.start[0] for item in _tokens(code) if item.type == tokenize.COMMENT}
    documented = set()
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, (ast.Module,) + DEFINITIONS) and ast.get_docstring(node) is not None:
            first = node.body[0]
            documented.update(range(first.lineno, first.end_lineno + 1))
    lines = len(code.splitlines())
    return dict(total_comments=len(comments), docstring_lines=len(documented),
                comment_ratio=round(len(comments) / lines, 3) if lines else 0)


def find_long_functions(code: str, max_lines: int = 50) -> list[tuple[str, int]]:
    long_functions = []
    for node in ast.walk(ast.parse(code)):
        if isinstance(node, FUNCTIONS):
            start = min([node.body[0].lineno] +
                        [part.lineno for part in getattr(node.body[0], "decorator_list", [])])
            size = node.end_lineno - start + 1
            if size > max_lines:
                long_functions.append((node.lineno, node.name, size))
    return [(name, size) for _, name, size in sorted(long_functions)]


def normalize_blank_lines_between_functions(code: str) -> str:
    statements = ast.parse(code).body
    lines = code.splitlines()
    for left, right in reversed(list(zip(statements, statements[1:]))):
        if not (isinstance(left, DEFINITIONS) and isinstance(right, DEFINITIONS)):
            continue
        start = min([right.lineno] + [decorator.lineno for decorator in right.decorator_list]) - 1
        insert_at = start
        while insert_at > left.end_lineno and not lines[insert_at - 1].strip():
            insert_at -= 1
        lines[insert_at:start] = ["", ""]
    return "\n".join(lines) + ("\n" if code.endswith(("\r", "\n")) else "")


def simple_linter(code: str) -> list[str]:
    issues = check_indentation(code)
    issues.extend(f"Строка {i}: больше 79 символов"
                  for i, line in enumerate(code.splitlines(), 1) if len(line) > 79)
    try:
        tree = ast.parse(code)
    except SyntaxError as error:
        issues.append(f"Строка {error.lineno}: {error.msg}")
        return issues
    for node in ast.walk(tree):
        if isinstance(node, FUNCTIONS):
            if ast.get_docstring(node) is None:
                issues.append(f"Строка {node.lineno}: у {node.name} отсутствует docstring")
            if not is_valid_python_identifier(node.name, "function"):
                issues.append(f"Строка {node.lineno}: имя {node.name} должно быть snake_case")
    issues.extend(f"Строка {i}: магическое число {value}" for i, value in find_magic_numbers(code))
    return issues


def _coverage(code):
    definitions = (node for node in ast.parse(code).body if isinstance(node, FUNCTIONS))
    documented = [ast.get_docstring(node) is not None for node in definitions]
    return round(mean(documented) * 100) if documented else 100


def style_report(code: str, module_name: str) -> str:
    module = extract_module_structure(code)
    lengths = line_length_stats(code)
    return "\n".join([
        f"Module: {module_name}",
        f"Total lines: {lengths['total_lines']}",
        f"Functions: {len(module['functions'])}",
        f"Classes: {len(module['classes'])}",
        f"Docstring coverage: {_coverage(code)}%",
        f"Lines over 79 chars: {lengths['lines_over_max']}",
        f"Magic numbers found: {len(find_magic_numbers(code))}",
    ])


def refactor_bad_code(code: str) -> str:
    """Преобразовать учебный фрагмент с одной функцией без вложенных областей."""
    tree = ast.parse(code.expandtabs(4))
    numbers = {}
    used_names = {node.id for node in ast.walk(tree) if isinstance(node, ast.Name)}
    used_names.update(to_pep8_name(name, "variable") for name in list(used_names))
    used_names.update(node.arg for node in ast.walk(tree) if isinstance(node, ast.arg))
    used_names.update(node.name for node in tree.body if isinstance(node, FUNCTIONS))

    class Cleanup(ast.NodeTransformer):
        def visit_FunctionDef(self, node):
            node.name = to_pep8_name(node.name, "function")
            self.generic_visit(node)
            if ast.get_docstring(node) is None:
                node.body.insert(0, ast.Expr(value=ast.Constant("Выполнить расчёт.")))
            return node

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Name(self, node):
            if not node.id.isupper():
                node.id = to_pep8_name(node.id, "variable")
            return node

        def visit_arg(self, node):
            node.arg = to_pep8_name(node.arg, "variable")
            return self.generic_visit(node)

        def number_name(self, value):
            if value in (-1, 0, 1):
                return None
            if value not in numbers:
                suffix = f"NEG_{-value}" if value < 0 else str(value)
                name = "NUMBER_" + suffix
                while name in used_names:
                    name += "_VALUE"
                numbers[value] = name
                used_names.add(name)
            return ast.Name(id=numbers[value], ctx=ast.Load())

        def visit_UnaryOp(self, node):
            if (isinstance(node.op, ast.USub) and isinstance(node.operand, ast.Constant)
                    and type(node.operand.value) is int):
                return self.number_name(-node.operand.value) or node
            return self.generic_visit(node)

        def visit_Constant(self, node):
            if type(node.value) is int:
                return self.number_name(node.value) or node
            return node

    transformed = Cleanup().visit(tree)
    start = 1 if ast.get_docstring(transformed) is not None else 0
    assignments = [ast.Assign([ast.Name(name, ast.Store())], ast.Constant(value))
                   for value, name in numbers.items()]
    transformed.body[start:start] = assignments
    rendered = ast.unparse(ast.fix_missing_locations(transformed))
    return rendered + "\n" if rendered else ""


def compare_module_versions(old_code: str, new_code: str) -> dict:
    old = extract_module_structure(old_code)
    new = extract_module_structure(new_code)
    result = {}
    for kind in ("functions", "classes"):
        before, after = set(old[kind]), set(new[kind])
        result[f"added_{kind}"] = sorted(after - before)
        result[f"removed_{kind}"] = sorted(before - after)
    result["docstring_coverage_old"] = _coverage(old_code)
    result["docstring_coverage_new"] = _coverage(new_code)
    return result

