"""Verify shipped integration translations stay aligned with the source strings."""

from __future__ import annotations

from collections import Counter
import json
from pathlib import Path
import re
import unittest

INTEGRATION_PATH = (
    Path(__file__).resolve().parents[1] / "custom_components" / "slce_videolock"
)
SOURCE_PATH = INTEGRATION_PATH / "strings.json"
LOCALES = (
    "en",
    "en-US",
    "es",
    "es-ES",
    "es-AR",
    "pt",
    "pt-BR",
    "pt-PT",
    "zh-Hans",
)
PLACEHOLDER_PATTERN = re.compile(r"\{[a-zA-Z0-9_]+\}")


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _strings(value: object, path: tuple[str, ...] = ()) -> dict[tuple[str, ...], str]:
    if isinstance(value, dict):
        return {
            key: text
            for child_key, child_value in value.items()
            for key, text in _strings(child_value, (*path, child_key)).items()
        }
    if isinstance(value, str):
        return {path: value}
    return {}


class TestTranslations(unittest.TestCase):
    def test_translation_keys_and_placeholders_match_source(self) -> None:
        source = _strings(_load_json(SOURCE_PATH))
        for locale in LOCALES:
            with self.subTest(locale=locale):
                translation_path = (
                    INTEGRATION_PATH / "translations" / f"{locale}.json"
                )
                translated = _strings(_load_json(translation_path))

                self.assertEqual(translated.keys(), source.keys())
                for key, source_text in source.items():
                    self.assertEqual(
                        Counter(PLACEHOLDER_PATTERN.findall(translated[key])),
                        Counter(PLACEHOLDER_PATTERN.findall(source_text)),
                        f"Placeholder mismatch at {locale}:{'.'.join(key)}",
                    )

    def test_entity_translation_keys_match_platforms(self) -> None:
        source = _load_json(SOURCE_PATH)["entity"]
        for platform in ("sensor", "binary_sensor", "event", "image"):
            with self.subTest(platform=platform):
                code = (INTEGRATION_PATH / f"{platform}.py").read_text(
                    encoding="utf-8"
                )
                code_keys = set(
                    re.findall(r'translation_key\s*=\s*"([^"]+)"', code)
                )
                self.assertEqual(code_keys, set(source[platform]))

    def test_brazilian_portuguese_entity_names_keep_accents(self) -> None:
        entities = _load_json(
            INTEGRATION_PATH / "translations" / "pt-BR.json"
        )["entity"]
        expected_names = {
            ("sensor", "unlock_fingerprint"): "Última digital",
            ("sensor", "unlock_password"): "Última senha",
            ("sensor", "unlock_card"): "Último cartão",
            ("sensor", "unlock_face"): "Último reconhecimento facial",
            ("sensor", "unlock_key"): "Última chave mecânica",
            ("sensor", "unlock_dynamic"): "Última senha dinâmica",
            ("sensor", "alarm_lock"): "Último alarme",
            ("sensor", "last_doorbell_time"): "Última campainha",
            ("image", "last_doorbell_image"): "Última foto — Campainha",
            ("image", "last_unlock_image"): "Última foto — Acesso liberado",
            ("image", "last_alarm_image"): "Última foto — Alarme",
        }

        for (platform, key), expected_name in expected_names.items():
            with self.subTest(platform=platform, key=key):
                self.assertEqual(entities[platform][key]["name"], expected_name)
        self.assertNotIn("?", json.dumps(entities, ensure_ascii=False))
