"""Учебная файловая почта. Использует только стандартную библиотеку."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import datetime, timezone
from fnmatch import fnmatch
from pathlib import Path
from zipfile import BadZipFile, ZIP_DEFLATED, ZipFile

WORK = Path(__file__).resolve().parent / "workspace"
DATA, OUTBOX, INBOX = (WORK / name for name in ("data", "outbox", "inbox"))
REPORT_FIELDS = ("name", "relative_path", "size_bytes", "modified")
CHUNK_SIZE = 4096
RESERVED = re.compile(r"(?i:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|COM[1-9¹²³]|LPT[1-9¹²³])")


def prepare() -> None:
    """Создать локальные тестовые файлы, сохранив существующие."""
    for folder in (DATA / "nested", OUTBOX, INBOX):
        folder.mkdir(parents=True, exist_ok=True)
    samples = {
        "notes.txt": "Команда Север. Замеры на учебном стенде: 18.2 и 19.1.\n".encode(),
        "log.txt": "Команда Юг. Приняли оба показания.\n".encode(),
        "nested/task.txt": "Сверить контрольную сумму перед публикацией результата.\n".encode(),
        "sample.bin": bytes.fromhex("00 1D 38 00 FF 81"),
    }
    for relative_name, content in samples.items():
        try:
            with (DATA / relative_name).open("xb") as target:
                target.write(content)
        except FileExistsError:
            continue
    print(f"Учебные файлы в {DATA}")


def scan_files(folder: Path, pattern: str = "*", min_size: int = 0) -> list[dict]:
    """Отобрать файлы по имени и размеру и отсортировать результат."""
    selected = (path for path in folder.rglob("*")
                if fnmatch(path.name, pattern) and path.is_file())
    matches = []
    for path in selected:
        info = path.stat()
        if info.st_size >= min_size:
            matches.append({
                "name": path.name,
                "relative_path": str(path.relative_to(folder)),
                "size_bytes": info.st_size,
                "modified": datetime.fromtimestamp(info.st_mtime).isoformat(timespec="seconds"),
            })
    return sorted(matches, key=lambda item: (item["name"], item["relative_path"]))


def _chunks(stream):
    return iter(lambda: stream.read(CHUNK_SIZE), b"")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in _chunks(stream):
            digest.update(block)
    return digest.hexdigest()


def _valid_team(name):
    return isinstance(name, str) and name.isidentifier()


def _safe_filename(name):
    return (isinstance(name, str) and bool(name) and not name.endswith((".", " "))
            and re.search(r'[<>:"/\\|?*\x00-\x1f]', name) is None
            and RESERVED.fullmatch(name.split(".", 1)[0].rstrip()) is None)


def create_package(source: Path, sender: str, recipient: str, outbox: Path = OUTBOX) -> Path:
    source = Path(source)
    if not source.is_file():
        raise FileNotFoundError(source)
    if not _safe_filename(source.name):
        raise ValueError("Недопустимое имя файла")
    if not _valid_team(sender) or not _valid_team(recipient):
        raise ValueError("Имена команд должны быть идентификаторами")
    outbox.mkdir(parents=True, exist_ok=True)
    target = outbox / f"{sender}__{recipient}__{source.stem}.zip"
    digest = hashlib.sha256()
    total = 0
    with target.open("xb") as raw_output:
        try:
            with ZipFile(raw_output, "w", compression=ZIP_DEFLATED) as archive:
                with source.open("rb") as stream, archive.open(f"files/{source.name}", "w") as entry:
                    for block in _chunks(stream):
                        entry.write(block)
                        digest.update(block)
                        total += len(block)
                manifest = dict(version=1, sender=sender, recipient=recipient, filename=source.name,
                                size_bytes=total, sha256=digest.hexdigest(),
                                created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"))
                archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        except BaseException:
            raw_output.close()
            target.unlink(missing_ok=True)
            raise
    return target


def _read_package(package, recipient):
    try:
        with ZipFile(package) as archive:
            members = Counter(archive.namelist())
            if members["manifest.json"] != 1:
                raise ValueError("В ZIP должен быть один манифест")
            manifest = json.loads(archive.read("manifest.json").decode("utf-8"))
            if (not isinstance(manifest, dict) or type(manifest.get("version")) is not int
                    or manifest["version"] != 1):
                raise ValueError("Поддерживается манифест версии 1")
            name = manifest["filename"]
            if not _safe_filename(name):
                raise ValueError("Недопустимое имя файла")
            if not _valid_team(manifest["sender"]) or not _valid_team(manifest["recipient"]):
                raise ValueError("Недопустимое имя команды")
            if recipient is not None and manifest["recipient"] != recipient:
                raise ValueError("Адресат пакета не совпадает")
            expected_size = manifest["size_bytes"]
            expected_hash = manifest["sha256"]
            if type(expected_size) is not int or expected_size < 0:
                raise ValueError("Некорректный размер")
            if not isinstance(expected_hash, str) or re.fullmatch(r"[0-9a-f]{64}", expected_hash) is None:
                raise ValueError("Некорректный SHA-256")
            member = f"files/{name}"
            if members[member] != 1:
                raise ValueError("В ZIP должна быть одна запись для указанного файла")
            if archive.getinfo(member).file_size != expected_size:
                raise ValueError("Размер файла не совпадает с манифестом")
            data = archive.read(member)
            if len(data) != expected_size:
                raise ValueError("Размер файла не совпадает с манифестом")
            if hashlib.sha256(data).hexdigest() != expected_hash:
                raise ValueError("SHA-256 не совпадает с манифестом")
    except (BadZipFile, KeyError, UnicodeError, RuntimeError) as error:
        raise ValueError("Неверный ZIP или манифест") from error
    return name, data


def receive_package(package: Path, inbox: Path = INBOX, recipient: str | None = None) -> Path:
    name, data = _read_package(package, recipient)
    inbox.mkdir(parents=True, exist_ok=True)
    destination = inbox / name
    with destination.open("xb") as output:
        try:
            output.write(data)
            output.flush()
        except BaseException:
            output.close()
            destination.unlink(missing_ok=True)
            raise
    return destination


def save_report(items: list[dict], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        table = csv.DictWriter(output, fieldnames=REPORT_FIELDS)
        table.writeheader()
        table.writerows(items)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare")
    commands.add_parser("report")
    scan = commands.add_parser("scan")
    scan.add_argument("--pattern", default="*")
    scan.add_argument("--min-size", type=int, default=0)
    pack = commands.add_parser("pack")
    pack.add_argument("--file", default="notes.txt")
    pack.add_argument("--sender", required=True)
    pack.add_argument("--recipient", required=True)
    receive = commands.add_parser("receive")
    receive.add_argument("--package", type=Path, required=True)
    receive.add_argument("--recipient", required=True)
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            prepare()
        elif args.command == "scan":
            print(json.dumps(scan_files(DATA, args.pattern, args.min_size), ensure_ascii=False, indent=2))
        elif args.command == "pack":
            source = (DATA / args.file).resolve()
            if DATA.resolve() not in source.parents:
                raise ValueError("Файл должен находиться внутри workspace/data")
            print(create_package(source, args.sender, args.recipient))
        elif args.command == "receive":
            print(receive_package(args.package, recipient=args.recipient))
        else:
            report = WORK / "report.csv"
            save_report(scan_files(DATA), report)
            print(report)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Операция отклонена. {error}\n")


if __name__ == "__main__":
    main()

