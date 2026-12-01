"""Создать отдельный тестовый ZIP с изменённым байтом учебного файла."""

import argparse
import json
from pathlib import Path
from zipfile import ZipFile


def make_damaged_copy(original):
    target = original.with_name("corrupted_" + original.name)
    with ZipFile(original) as archive:
        manifest = archive.read("manifest.json")
        member = "files/" + json.loads(manifest)["filename"]
        content = archive.read(member)
    if not content:
        raise ValueError("Для примера нужен непустой учебный файл")
    changed = bytes([content[0] ^ 1]) + content[1:]
    with ZipFile(target, "x") as archive:
        archive.writestr("manifest.json", manifest)
        archive.writestr(member, changed)
    return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    print(make_damaged_copy(parser.parse_args().package))

