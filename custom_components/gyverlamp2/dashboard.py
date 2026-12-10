"""Build a native Lovelace card from registered entity IDs (no custom JS)."""
from .alerts import PROFILE_KEYS

LABELS = {
    "ru": {
        "controls": "Управление", "alerts": "Оповещения", "tests": "Тестирование",
        "settings": "Настройки", "configure": "Настроить профили",
        "previous": "Предыдущий пресет", "next": "Следующий пресет",
        "critical": "Критическое", "warning": "Предупреждение", "info": "Информационное",
        "success": "Успешное завершение", "custom": "Пользовательское",
        "test": "Тест", "active": "Оповещение активно",
    },
    "en": {
        "controls": "Controls", "alerts": "Alerts", "tests": "Test alerts",
        "settings": "Settings", "configure": "Configure profiles",
        "previous": "Previous preset", "next": "Next preset",
        "critical": "Critical", "warning": "Warning", "info": "Information",
        "success": "Success", "custom": "Custom",
        "test": "Test", "active": "Alert active",
    },
}


def build_card(entities, language="en"):
    """entities maps (domain, stable suffix) to (entity_id, user name)."""
    labels = LABELS.get(language, LABELS["en"])
    cards = []

    def row(domain, suffix, name=None):
        data = entities.get((domain, suffix))
        if not data:
            return None
        entity_id, custom_name = data
        result = {"entity": entity_id}
        if custom_name or name:
            result["name"] = custom_name or name
        return result

    def rows(specs):
        return [r for spec in specs if (r := row(*spec)) is not None]

    def card(title, entries):
        return {"type": "entities", "title": title, "show_header_toggle": False, "entities": entries}

    controls = rows([("light", "light"), ("select", "preset"), ("number", "brightness"),
                     ("number", "speed"), ("number", "scale"), ("number", "hue"),
                     ("light", "effect_color"), ("switch", "rotation"), ("number", "off_timer")])
    if controls:
        cards.append(card(labels["controls"], controls))
    navigation = []
    for key in ("previous", "next"):
        data = row("button", key, labels[key])
        if data:
            navigation.append({"type": "button", **data, "show_state": False,
                               "tap_action": {"action": "perform-action", "perform_action": "button.press",
                                              "target": {"entity_id": data["entity"]}}})
    if navigation:
        cards.append({"type": "horizontal-stack", "cards": navigation})

    switches, tests = [], []
    for key in PROFILE_KEYS:
        switch = row("switch", f"alert_{key}", labels[key])
        if switch:
            switches.append(switch)
        name = switch.get("name", labels[key]) if switch else labels[key]
        test = row("button", f"alert_test_{key}", f"{labels['test']}: {name}")
        if test:
            tests.append(test)
    active = row("binary_sensor", "alert_active", labels["active"])
    if switches or tests or active:
        entries = ([active] if active else []) + switches
        if tests:
            if entries:
                entries.append({"type": "section", "label": labels["tests"]})
            entries.extend(tests)
        cards.append(card(labels["alerts"], entries))
        cards.append({"type": "button", "name": labels["configure"], "icon": "mdi:cog",
                      "tap_action": {"action": "navigate",
                                     "navigation_path": "/config/integrations/integration/gyverlamp2"}})

    settings = rows([("button", "restart"), ("sensor", "diag_version"),
                     ("sensor", "diag_rssi"), ("sensor", "diag_uptime"),
                     ("binary_sensor", "online")])
    if settings:
        cards.append(card(labels["settings"], settings))
    return {"type": "vertical-stack", "cards": cards}
