"""Non-destructive aliases for subject directory names, including the old SIGAA sanitizer."""
from collections import defaultdict
import re
import unicodedata


def folder_name(name: str) -> str:
    return unicodedata.normalize("NFC", name.strip()).replace(" ", "_").strip("_")


def comparison_key(name: str) -> str:
    # Keep course codes, class suffixes and separators; do not fuzzy-match subjects.
    return "".join(c for c in unicodedata.normalize("NFD", folder_name(name))
                   if not unicodedata.combining(c)).casefold()


def legacy_name(name: str) -> str:
    # Mirrors the previous JS course-title sanitizer, not a general fuzzy match.
    return re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").casefold()


def exact_key(name: str) -> str:
    return folder_name(name).casefold()


def safe_subject_name(name: str) -> bool:
    return bool(name and name.strip() and name not in {".", ".."} and ".." not in name
                and not name.startswith("_") and all(
                    c in "_-. " or unicodedata.category(c)[0] in {"L", "M", "N"}
                    for c in name))


class SubjectAliases:
    def __init__(self, names):
        self.names = sorted({n for n in names if isinstance(n, str) and safe_subject_name(n)})
        self.accented_spellings = defaultdict(set)
        for name in self.names:
            if not folder_name(name).isascii():
                self.accented_spellings[comparison_key(name)].add(exact_key(name))
        self.legacy_targets = defaultdict(set)
        for name in self.names:
            # Old sync saw spaces, whereas stored folder names contain underscores.
            if not folder_name(name).isascii():
                for variant in {name, folder_name(name), folder_name(name).replace("_", " ")}:
                    self.legacy_targets[legacy_name(variant)].add(self._normalized_key(name))
        self.groups = defaultdict(list)
        for name in self.names:
            self.groups[self.key(name)].append(name)

    def _normalized_key(self, name: str) -> str:
        key = comparison_key(name)
        if len(self.accented_spellings.get(key, ())) > 1:
            # Multiple distinct accented spellings are ambiguous; preserve them.
            return exact_key(name)
        return key

    def key(self, name: str) -> str:
        if folder_name(name).isascii():
            targets = self.legacy_targets.get(exact_key(name), set())
            if len(targets) == 1:
                return next(iter(targets))
        return self._normalized_key(name)

    def aliases(self, name: str) -> list[str]:
        return list(self.groups.get(self.key(name), []))

    def preferred(self, name: str) -> str:
        candidates = self.aliases(name) or [name]
        return min(candidates, key=lambda n: (
            not any(ord(c) > 127 for c in folder_name(n)),
            n != folder_name(n), n.casefold(), n,
        ))

    def representatives(self) -> list[str]:
        return sorted(self.preferred(group[0]) for group in self.groups.values())
