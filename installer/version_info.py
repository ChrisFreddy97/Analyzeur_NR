"""Écrit le fichier de version Windows de l'exécutable (onglet « Détails » des propriétés du fichier).

    python -m installer.version_info <fichier de sortie>

La version vient de ``analyzeur_nr.__version__`` ; utilisé par build.ps1 (option --version-file de
PyInstaller).
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analyzeur_nr import APP_NAME, __version__  # noqa: E402

TEMPLATE = """# UTF-8
VSVersionInfo(
  ffi=FixedFileInfo(filevers={nums}, prodvers={nums}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040C04B0', [
      StringStruct('CompanyName', 'Nanoe'),
      StringStruct('FileDescription', {name!r}),
      StringStruct('FileVersion', {version!r}),
      StringStruct('InternalName', 'TraitementRelevesNR'),
      StringStruct('OriginalFilename', 'TraitementRelevesNR.exe'),
      StringStruct('ProductName', {name!r}),
      StringStruct('ProductVersion', {version!r})])]),
    VarFileInfo([VarStruct('Translation', [0x040C, 1200])])
  ]
)
"""


def version_numbers(version: str = __version__) -> tuple[int, int, int, int]:
    """« 0.3.0 » -> (0, 3, 0, 0), forme attendue par Windows."""
    parts = [int(p) for p in version.split(".")]
    return tuple((parts + [0, 0, 0, 0])[:4])  # type: ignore[return-value]


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    text = TEMPLATE.format(nums=version_numbers(), name=APP_NAME, version=__version__)
    Path(sys.argv[1]).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
