"""Load UTF-8 ticker catalogs once, grouping translations by their shared IDs."""

from functools import lru_cache
from pathlib import Path


def load_catalogs(directory):
    languages, catalogs = {}, {}
    for path in sorted(directory.glob("*.txt")):
        code = path.stem
        entries = {}
        texts = set()
        for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if code not in languages:
                if "|" in line:
                    raise ValueError(f"{path}:{number}: expected a language name")
                languages[code] = line
                continue
            parts = [part.strip() for part in line.split("|")]
            if len(parts) == 2:
                # Unnumbered entries are local to this file.
                key = (code, number)
            elif len(parts) == 3 and parts[0]:
                key = parts.pop(0)
            else:
                raise ValueError(f"{path}:{number}: expected [ID |] Credit | Text")
            credit, text = parts
            if not credit or not text or key in entries or text in texts:
                raise ValueError(f"{path}:{number}: missing credit/text or duplicate ID/text")
            entries[key] = f"{text}  -  {credit}"
            texts.add(text)
        if not entries:
            raise ValueError(f"{path}: no sayings")
        catalogs[code] = entries
    return languages, catalogs


LANGUAGES, CATALOGS = load_catalogs(Path(__file__).resolve().parents[1] / "sayings")
if "de" not in CATALOGS:
    raise ValueError("Missing default ticker catalog de.txt")


@lru_cache(maxsize=32)
def lines_for(languages):
    """Build one queue entry per saying, with only the selected translations."""
    groups = {}
    for code in languages:
        for key, line in CATALOGS[code].items():
            groups.setdefault(key, []).append(line)
    return tuple(tuple(variants) for variants in groups.values())
