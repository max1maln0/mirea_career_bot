"""Create a checked SQLite copy or restore a snapshot into a new file."""
import argparse
import os
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path


def snapshot(source: Path, destination: Path) -> None:
    source = source.resolve(strict=True)
    if destination.exists():
        raise FileExistsError("Файл назначения уже существует.")
    destination.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        staged = Path(temp) / "snapshot.sqlite3"
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src, \
                closing(sqlite3.connect(staged)) as dst:
            src.backup(dst, pages=256)
            tables = {row[0] for row in dst.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"consultations", "resumes", "student_profiles", "link_outbox"} <= tables:
                raise ValueError("Это не база Центра карьеры.")
            if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)] or \
                    dst.execute("PRAGMA foreign_key_check").fetchone():
                raise ValueError("Копия не прошла проверку целостности.")
        staged.chmod(0o600)
        # Publish only a complete file. A concurrent run cannot overwrite it.
        os.link(staged, destination)


def main():
    parser = argparse.ArgumentParser(description="Скопировать базу ЦК в новый файл с проверкой целостности.")
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        snapshot(args.source, args.destination)
    except (OSError, sqlite3.Error, ValueError) as exc:
        parser.exit(1, f"Не удалось создать копию. {exc}\n")
    print(f"Копия проверена и сохранена в {args.destination}")


if __name__ == "__main__":
    main()
