#!/usr/bin/env python3
"""Scaffold a project-local Codex plugin or check a packaged collection of skills."""

# Codex manifests and marketplace layout adapted from OpenAI's plugin-creator.
# See ../licenses/OPENAI-APACHE-2.0.txt.

import argparse
import json
import re
import tempfile
from pathlib import Path

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
PORTABLE = Path("plugin.json")
CODEX = Path(".codex-plugin/plugin.json")
MARKETPLACE = Path(".agents/plugins/marketplace.json")


def check_name(name, field):
    if not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name):
        raise ValueError(f"Поле {field} требует строчных латинских букв, цифр и дефисов")
    return name


def require_string(data, field):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Заполни {field}")
    return value


def read_json(path):
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Ожидается объект JSON: {path}")
    return value


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def scaffold(args):
    if args.root.exists() or args.root.is_symlink():
        raise ValueError("Для каркаса выбери новый каталог. Существующий пакет обновляй отдельной правкой.")
    name = check_name(args.name, "name")
    default_market = name + "-local" if len(name) <= 58 else name
    market = check_name(args.marketplace or default_market, "marketplace")
    meta = {
        "name": name,
        "version": require_string(vars(args), "version"),
        "description": require_string(vars(args), "description"),
    }
    if args.author:
        meta["author"] = {"name": args.author}
    if args.repository:
        meta["repository"] = args.repository
    display = require_string(vars(args), "display_name")
    with tempfile.TemporaryDirectory(dir=args.root.parent, prefix=".plugin-scaffold-") as stage:
        package = Path(stage) / name
        (package / "skills").mkdir(parents=True)
        write_json(package / PORTABLE, {
            "$schema": "https://agent-plugins.org/schemas/1.0.0/plugin.schema.json",
            **meta,
        })
        write_json(package / CODEX, {**meta, "skills": "./skills/", "interface": {"displayName": display}})
        write_json(package / MARKETPLACE, {
            "name": market,
            "interface": {"displayName": display},
            "plugins": [{
                "name": name,
                "source": {"source": "local", "path": "./"},
                "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                "category": "Productivity",
            }],
        })
        if args.root.exists() or args.root.is_symlink():
            raise ValueError(f"Целевой каталог уже появился: {args.root}")
        package.rename(args.root)
    print(f"Каркас создан: {args.root}")


def check(root, marketplace):
    manifests = [read_json(root / path) for path in (CODEX, PORTABLE) if (root / path).is_file()]
    if not manifests:
        raise ValueError("В каталоге отсутствует манифест плагина")
    name = check_name(manifests[0].get("name"), "name")
    version = require_string(manifests[0], "version")
    for manifest in manifests:
        require_string(manifest, "description")
        if (manifest.get("name"), manifest.get("version")) != (name, version):
            raise ValueError("Манифесты должны объявлять одинаковое имя и версию")

    folder = manifests[0].get("skills", "skills")
    if not isinstance(folder, str) or not folder.strip() or Path(folder).is_absolute():
        raise ValueError("Поле skills должно содержать относительный путь")
    skills = (root / folder).resolve()
    if not skills.is_relative_to(root):
        raise ValueError("Каталог скиллов выходит за пределы пакета")
    entries = sorted(entry for entry in skills.glob("*/SKILL.md") if entry.is_file())
    if not entries:
        raise ValueError("В пакете нужен хотя бы один каталог с SKILL.md")
    for entry in entries:
        if not entry.resolve().is_relative_to(skills):
            raise ValueError(f"SKILL.md выходит за пределы пакета: {entry}")
        check_name(entry.parent.name, "каталог скилла")

    catalog = None
    if marketplace or (root / MARKETPLACE).is_file():
        path = marketplace.resolve() if marketplace else root / MARKETPLACE
        data = read_json(path)
        catalog = check_name(data.get("name"), "имя каталога установки")
        candidates = data.get("plugins")
        if not isinstance(candidates, list) or any(not isinstance(item, dict) for item in candidates):
            raise ValueError("В marketplace.json поле plugins должно содержать список записей")
        matched = [item for item in candidates if item.get("name") == name]
        if len(matched) != 1:
            raise ValueError(f"В marketplace.json нужна ровно одна запись для {name}")
        source = matched[0].get("source")
        if not isinstance(source, dict) or source.get("source") != "local":
            raise ValueError("Для проверки локальной установки нужен источник local")
        location = Path(require_string(source, "path"))
        base = path.parent.parent.parent
        if location.is_absolute() or (base / location).resolve() != root:
            raise ValueError("Источник в marketplace.json должен указывать на каталог плагина")
    print(f"Пакет проверен: {name} {version}")
    print("Скиллы: " + ", ".join(entry.parent.name for entry in entries))
    if catalog:
        print(f"Имя для установки: {name}@{catalog}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    create = actions.add_parser("scaffold")
    create.add_argument("root", type=Path)
    create.add_argument("--name", required=True)
    create.add_argument("--display-name", required=True)
    create.add_argument("--description", required=True)
    create.add_argument("--version", default="0.1.0")
    create.add_argument("--author")
    create.add_argument("--repository")
    create.add_argument("--marketplace")
    validate = actions.add_parser("check")
    validate.add_argument("root", type=Path)
    validate.add_argument("--marketplace", type=Path)
    args = parser.parse_args()
    try:
        if args.action == "scaffold":
            scaffold(args)
        else:
            check(args.root.resolve(), args.marketplace)
    except (OSError, ValueError) as err:
        parser.exit(1, f"{err}\n")


if __name__ == "__main__":
    main()
