"""Tests for native dashboard generation."""
import importlib
from pathlib import Path
import sys
import types
import unittest

package = types.ModuleType("gyverlamp2")
package.__path__ = [str(Path(__file__).resolve().parents[1] / "custom_components" / "gyverlamp2")]
sys.modules.setdefault("gyverlamp2", package)
build_card = importlib.import_module("gyverlamp2.dashboard").build_card


class DashboardTests(unittest.TestCase):
    def test_grouping_and_real_entity_ids(self):
        entities = {
            ("light", "light"): ("light.lamp_custom_id", None),
            ("button", "previous"): ("button.prev_id", None),
            ("button", "next"): ("button.next_id", None),
            ("switch", "alert_critical"): ("switch.door_alert", "Дверь"),
            ("button", "alert_test_critical"): ("button.door_test", None),
            ("switch", "alert_success"): ("switch.green", None),
        }
        cards = build_card(entities, "ru")["cards"]
        self.assertEqual(cards[0]["entities"], [{"entity": "light.lamp_custom_id"}])
        self.assertEqual(cards[1]["type"], "horizontal-stack")
        self.assertEqual([x["entity"] for x in cards[1]["cards"]], ["button.prev_id", "button.next_id"])
        self.assertEqual(cards[2]["title"], "Оповещения")
        self.assertEqual(cards[2]["entities"], [
            {"entity": "switch.door_alert", "name": "Дверь"},
            {"entity": "switch.green", "name": "Успешное завершение"},
            {"type": "section", "label": "Тестирование"},
            {"entity": "button.door_test", "name": "Тест: Дверь"},
        ])
        self.assertEqual(cards[3]["tap_action"]["navigation_path"], "/config/integrations/integration/gyverlamp2")

    def test_no_missing_entities_or_empty_alert_card(self):
        card = build_card({("light", "light"): ("light.only", None)}, "en")
        self.assertEqual(len(card["cards"]), 1)
        self.assertEqual(build_card({}, "en")["cards"], [])
