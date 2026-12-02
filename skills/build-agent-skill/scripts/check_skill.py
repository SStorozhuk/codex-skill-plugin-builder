#!/usr/bin/env python3
"""Validate an Agent Skill's frontmatter and optional Codex UI metadata."""

# Based on OpenAI Codex's skill-creator quick_validate.py under Apache-2.0.
# OpenAI Codex. Copyright 2025 OpenAI.
# See ../licenses/OPENAI-APACHE-2.0.txt. Adds directory and UI checks and a Ruby
# fallback for macOS environments without PyYAML.

import argparse
import json
import re
import shutil
import subprocess
from pathlib import Path

NAME = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
FRONTMATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*(?:\n|$)", re.DOTALL)
ALLOWED_FIELDS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}


def read_yaml(content):
    try:
        import yaml
    except ImportError:
        ruby = shutil.which("ruby")
        if ruby is None:
            raise ValueError("Для проверки YAML нужен PyYAML или Ruby.") from None
        result = subprocess.run(
            [ruby, "-ryaml", "-rjson", "-e", "puts JSON.generate(YAML.safe_load(STDIN.read))"],
            input=content,
            capture_output=True,
            encoding="utf-8",
        )
        if result.returncode:
            details = result.stderr.strip().splitlines()
            reason = details[0] if details else f"Ruby завершился с кодом {result.returncode}"
            raise ValueError("Ошибка YAML: " + reason)
        return json.loads(result.stdout)
    try:
        return yaml.safe_load(content)
    except yaml.YAMLError as err:
        raise ValueError(f"Ошибка YAML: {err}") from err


def check_skill(folder):
    document = (folder / "SKILL.md").read_text(encoding="utf-8")
    match = FRONTMATTER.match(document)
    if not match:
        raise ValueError("В SKILL.md нужен блок YAML между строками ---")
    header = read_yaml(match.group(1))
    if not isinstance(header, dict):
        raise ValueError("Метаданные SKILL.md должны быть объектом YAML")
    extra = set(header) - ALLOWED_FIELDS
    if extra:
        names = ", ".join(sorted(str(name) for name in extra))
        raise ValueError(f"Неизвестные поля SKILL.md: {names}")
    name = header.get("name")
    if not isinstance(name, str) or len(name) > 64 or not NAME.fullmatch(name):
        raise ValueError("Поле name требует строчных латинских букв, цифр и дефисов, до 64 символов")
    if folder.name != name:
        raise ValueError(f"Поле name должно совпадать с названием каталога {folder.name}")
    description = header.get("description")
    if (
        not isinstance(description, str)
        or not description.strip()
        or len(description) > 1024
        or description.lstrip().startswith("[TODO:")
        or any(mark in description for mark in "<>")
    ):
        raise ValueError("Заполни description без шаблонного текста и угловых скобок, до 1024 символов")
    body = document[match.end():]
    if not body.strip():
        raise ValueError("В SKILL.md отсутствуют инструкции")

    fence = ""
    for line in body.splitlines():
        marker = re.match(r"^[ \t]*(?:[-+*]\s+|\d+[.)]\s+)?(\x60{3,}|~{3,})(.*)$", line)
        if marker:
            token, tail = marker.groups()
            if not fence:
                fence = token
            elif fence[0] == token[0] and len(token) >= len(fence) and not tail.strip():
                fence = ""
        elif not fence and re.fullmatch(r" {0,3}\[TODO:[^\n]*\][ \t]*", line):
            raise ValueError("В SKILL.md осталось незаполненное поле")

    metadata = folder / "agents" / "openai.yaml"
    if metadata.is_file():
        interface_config = read_yaml(metadata.read_text(encoding="utf-8"))
        if not isinstance(interface_config, dict):
            raise ValueError("agents/openai.yaml должен содержать объект")
        interface = interface_config.get("interface", {})
        if not isinstance(interface, dict):
            raise ValueError("Поле interface должно содержать объект")
        for key in ("display_name", "short_description", "default_prompt"):
            if key in interface and (not isinstance(interface[key], str) or not interface[key].strip()):
                raise ValueError(f"Поле interface.{key} требует непустую строку")
        short = interface.get("short_description")
        if short and not 25 <= len(short) <= 64:
            raise ValueError("В short_description должно быть от 25 до 64 символов")
        prompt = interface.get("default_prompt")
        if prompt and not re.search(r"\$" + re.escape(name) + r"(?![a-z0-9-])", prompt):
            raise ValueError(f"В default_prompt укажи ${name}")
    return name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="+")
    args = parser.parse_args()
    for folder in args.folder:
        try:
            name = check_skill(folder.absolute())
        except (OSError, ValueError) as err:
            parser.exit(1, f"{folder}: {err}\n")
        print(f"Структура скилла проверена: {name}")


if __name__ == "__main__":
    main()
