"""Corrections with only one right answer: imports that are missing, misplaced or left over, values
nobody uses, and a parenthesis closed with a brace.

Editors do this while people type. Doing it here means that an attempt of the model is never spent
on something that needs no judgement. The compiler and the linter say what is wrong, and only what
they name is touched.
"""

import posixpath
import re
from dataclasses import dataclass, field

from ai_factory.workspace.files import ProjectFiles

_SOURCES = "frontend/src/"
_EXPORT = re.compile(
    r"^export (?:async )?(?P<kind>function|const|class|interface|type) (?P<name>\w+)", re.MULTILINE
)
_REEXPORT = re.compile(r"^export \{(?P<names>[^}]*)\} from ", re.MULTILINE)
_IMPORT = re.compile(
    r"^import (?P<type>type )?\{(?P<names>[^}]*)\} from [\"'](?P<module>[^\"']+)[\"'];?[ \t]*\n",
    re.MULTILINE,
)
_MISSING = re.compile(r"Cannot find name '(\w+)'")
_UNUSED_IMPORT = re.compile(r"'(\w+)' is imported but never used")
_UNUSED_VALUE = re.compile(r"^Line (\d+): \w+ '(\w+)' is declared but never used")
_UNCLOSED = re.compile(r"^Line (\d+): '\)' expected")
_DESTRUCTURED = re.compile(r"^(?P<start>\s*const \{ )(?P<names>.+)(?P<end> \} = .+;)$")


@dataclass(frozen=True)
class Export:
    module: str
    """Location of the module in the project without its extension, or the name of a package."""
    is_type: bool = False


_PACKAGES = {
    **{
        name: Export("react")
        for name in ("useCallback", "useEffect", "useId", "useMemo", "useRef", "useState")
    },
    **{name: Export("react", True) for name in ("ChangeEvent", "FormEvent", "ReactNode")},
    **{name: Export("react-router") for name in ("Link", "useNavigate", "useSearchParams")},
}


def exports_of(files: ProjectFiles) -> dict[str, Export]:
    """What the modules of the frontend offer, and where to import it from."""
    found = dict(_PACKAGES)
    for path in files.paths():
        if not path.startswith(_SOURCES) or not path.endswith((".ts", ".tsx")) or ".test." in path:
            continue
        module = path.rsplit(".", 1)[0].removesuffix("/index")
        code = files.read(path)
        for match in _EXPORT.finditer(code):
            # An index is the public face of its folder, so what it offers is not taken from inside.
            found.setdefault(
                match["name"], Export(module, is_type=match["kind"] in {"interface", "type"})
            )
        for match in _REEXPORT.finditer(code):
            for item in _names(match["names"]):
                found[item.removeprefix("type ")] = Export(module, item.startswith("type "))
    return found


def tidy(path: str, code: str, problems: list[str], exports: dict[str, Export]) -> str:
    """The same code with the mechanical part of ``problems`` corrected."""
    code = _close_parentheses(_without_unused_values(code, problems), problems)
    block = _Imports.of(path, code)
    block.correct_modules(exports)
    for problem in problems:
        for name in _MISSING.findall(problem):
            block.add(name, exports)
        for name in _UNUSED_IMPORT.findall(problem):
            block.remove(name)
    return block.write()


@dataclass
class _Imports:
    """The named imports of a file. Any other kind of import stays where it is."""

    path: str
    code: str
    modules: dict[str, dict[str, bool]] = field(default_factory=dict)
    """For each module as it is written, its names and whether they are types."""
    changed: bool = False

    @classmethod
    def of(cls, path: str, code: str) -> "_Imports":
        block = cls(path, code)
        for match in _IMPORT.finditer(code):
            names = block.modules.setdefault(match["module"], {})
            for item in _names(match["names"]):
                names[item.removeprefix("type ")] = bool(match["type"]) or item.startswith("type ")
        return block

    def correct_modules(self, exports: dict[str, Export]) -> None:
        """Take each name from the module that really offers it."""
        for module, names in list(self.modules.items()):
            for name in list(names):
                export = exports.get(name)
                if export is not None and self._address(export) != module:
                    del names[name]
                    self._put(name, export)

    def add(self, name: str, exports: dict[str, Export]) -> None:
        export = exports.get(name)
        if export is not None and export.module != _module_of(self.path):
            self._put(name, export)

    def remove(self, name: str) -> None:
        for names in self.modules.values():
            for item in [item for item in names if item.rpartition(" as ")[2] == name]:
                del names[item]
                self.changed = True

    def write(self) -> str:
        if not self.changed:
            return self.code
        lines = [
            _statement(module, names)
            for module, names in sorted(self.modules.items(), key=lambda item: _order(item[0]))
            if names
        ]
        rest = _IMPORT.sub("", self.code).lstrip("\n")
        separator = "" if rest.startswith("import ") else "\n"
        return "".join(lines) + separator + rest

    def _put(self, name: str, export: Export) -> None:
        self.modules.setdefault(self._address(export), {})[name] = export.is_type
        self.changed = True

    def _address(self, export: Export) -> str:
        if not export.module.startswith(_SOURCES):
            return export.module
        relative = posixpath.relpath(export.module, posixpath.dirname(self.path))
        return relative if relative.startswith(".") else f"./{relative}"


def _statement(module: str, names: dict[str, bool]) -> str:
    ordered = sorted(names, key=str.lower)
    if all(names.values()):
        return f'import type {{ {", ".join(ordered)} }} from "{module}";\n'
    listed = ", ".join(f"type {name}" if names[name] else name for name in ordered)
    return f'import {{ {listed} }} from "{module}";\n'


def _order(module: str) -> tuple[bool, int, str]:
    """Packages first, then what is further away in the project."""
    return module.startswith("."), -module.count("../"), module


def _names(text: str) -> list[str]:
    return [" ".join(item.split()) for item in text.split(",") if item.strip()]


def _module_of(path: str) -> str:
    return path.rsplit(".", 1)[0].removesuffix("/index")


def _close_parentheses(code: str, problems: list[str]) -> str:
    """`actions={(row) => ( ... }}` closes with a brace what a parenthesis had opened."""
    lines = code.splitlines(keepends=True)
    for problem in problems:
        match = _UNCLOSED.match(problem)
        if match and int(match[1]) <= len(lines):
            index = int(match[1]) - 1
            lines[index] = re.sub(r"^(\s*)\}\}$", r"\1)}", lines[index])
    return "".join(lines)


def _without_unused_values(code: str, problems: list[str]) -> str:
    unused = {
        (int(match[1]), match[2]) for problem in problems if (match := _UNUSED_VALUE.match(problem))
    }
    lines = code.splitlines()
    # From the end to the beginning, so that the numbers of the remaining ones are still right.
    for number, name in sorted(unused, reverse=True):
        if number <= len(lines):
            _remove_value(lines, number - 1, name)
    return "\n".join(lines) + "\n" if unused else code


def _remove_value(lines: list[str], index: int, name: str) -> None:
    line = lines[index]
    destructured = _DESTRUCTURED.match(line)
    if destructured:
        # `data: books = []` declares `books`.
        kept = [
            item
            for item in _split(destructured["names"])
            if item.split("=")[0].split(":")[-1].strip() != name
        ]
        lines[index] = destructured["start"] + ", ".join(kept) + destructured["end"]
        if not kept:
            del lines[index]
        return
    indent = line[: len(line) - len(line.lstrip())]
    if not re.match(rf"{indent}(const|type|interface|function) {name}\b", line):
        return
    for end in range(index, len(lines)):
        closes = lines[end].startswith(indent) and not lines[end][len(indent) :].startswith(" ")
        if closes and lines[end].endswith((";", "}")):
            del lines[index : end + 1]
            return


def _split(text: str) -> list[str]:
    """Items separated by commas, except the commas inside brackets."""
    items, depth, current = [], 0, ""
    for character in text:
        depth += (character in "([{") - (character in ")]}")
        if character == "," and depth == 0:
            items.append(current.strip())
            current = ""
        else:
            current += character
    return [*items, current.strip()] if current.strip() else items
