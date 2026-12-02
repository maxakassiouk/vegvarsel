"""The bundled blueprint, run by Home Assistant's own automation engine."""

from __future__ import annotations

from pathlib import Path
import shutil

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry, async_mock_service

from custom_components.vegvarsel.const import EVENT_CLEARED, EVENT_DIGEST, EVENT_NEW

SOURCE = Path(__file__).parents[1] / "custom_components/vegvarsel/blueprints/automation/vegvarsel/route_alerts.yaml"

INCIDENT = {
    "config_entry_id": "e1",
    "route_id": "r1",
    "route": "Til jobb",
    "device_id": "dev1",
    "id": "NPRA_1",
    "kind": "closed",
    "kind_name": "Stengt veg",
    "summary": "Stengt veg · Fv658 / Ellingsøytunnelen — Tunnelen er stengt.",
    "road": "Fv658 / Ellingsøytunnelen",
    "description": "Tunnelen er stengt.",
    "distance_km": 3.3,
    "start": "2026-11-04T07:05:00+01:00",
    "end": None,
    "applies_now": True,
}


@pytest.fixture
async def calls(hass: HomeAssistant, tmp_path):
    hass.config.config_dir = str(tmp_path)
    target = tmp_path / "blueprints/automation/vegvarsel"
    target.mkdir(parents=True)
    shutil.copyfile(SOURCE, target / "route_alerts.yaml")
    calls = async_mock_service(hass, "test", "notify")
    yield calls


async def _automation(hass: HomeAssistant, **inputs) -> None:
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": {
                "use_blueprint": {
                    "path": "vegvarsel/route_alerts.yaml",
                    "input": {
                        "user_actions": [
                            {"action": "test.notify", "data": {"title": "{{ title }}", "message": "{{ message }}"}}
                        ],
                        **inputs,
                    },
                }
            }
        },
    )
    await hass.async_block_till_done()


async def test_new_incident(hass: HomeAssistant, calls) -> None:
    await _automation(hass)
    hass.bus.async_fire(EVENT_NEW, INCIDENT)
    await hass.async_block_till_done()
    (call,) = calls
    assert call.data["title"] == "🚧 Til jobb: Stengt veg"
    assert call.data["message"] == "Stengt veg · Fv658 / Ellingsøytunnelen — Tunnelen er stengt. (km 3.3)"


async def test_planned_incident_says_from_when(hass: HomeAssistant, calls) -> None:
    await _automation(hass)
    hass.bus.async_fire(EVENT_NEW, INCIDENT | {"applies_now": False})
    await hass.async_block_till_done()
    assert "From " in calls[0].data["message"]


async def test_filters(hass: HomeAssistant, calls) -> None:
    await _automation(hass, kinds=["accident"], routes=["another-device"])
    hass.bus.async_fire(EVENT_NEW, INCIDENT)
    await hass.async_block_till_done()
    assert calls == []


async def test_cleared(hass: HomeAssistant, calls) -> None:
    await _automation(hass)
    hass.bus.async_fire(EVENT_CLEARED, INCIDENT)
    await hass.async_block_till_done()
    assert calls[0].data["title"] == "✅ Til jobb: cleared"


async def test_digest_lists_incidents_and_all_clear_is_optional(hass: HomeAssistant, calls) -> None:
    await _automation(hass)
    digest = {
        "route_id": "r1", "route": "Til jobb", "device_id": "dev1", "reason": "evening_preview",
        "count": 1, "incidents": [INCIDENT], "summary": INCIDENT["summary"],
    }  # fmt: skip
    hass.bus.async_fire(EVENT_DIGEST, digest)
    hass.bus.async_fire(EVENT_DIGEST, digest | {"count": 0, "incidents": [], "summary": ""})
    await hass.async_block_till_done()
    (call,) = calls  # the empty one is not sent by default
    assert call.data["title"] == "🌙 Tomorrow, Til jobb"
    assert call.data["message"].startswith("• Stengt veg")


async def test_all_clear_when_asked(hass: HomeAssistant, calls) -> None:
    await _automation(hass, send_all_clear=True)
    hass.bus.async_fire(
        EVENT_DIGEST,
        {"route_id": "r1", "route": "Til jobb", "device_id": "dev1", "reason": "window_start", "count": 0, "incidents": []},
    )
    await hass.async_block_till_done()
    assert calls[0].data["title"] == "✅ Til jobb"
    assert calls[0].data["message"] == "Nothing reported on the route."


# --- whose route it is ------------------------------------------------------------


@pytest.fixture
async def phones(hass: HomeAssistant, calls):
    """Two people with a phone each, and the notify actions their apps would add."""
    devices = {}
    for user, name in (("user_me", "My phone"), ("user_dad", "Dad phone")):
        entry = MockConfigEntry(domain="mobile_app", data={"user_id": user}, title=name)
        entry.add_to_hass(hass)
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=entry.entry_id, identifiers={("mobile_app", name)}, name=name
        )
        devices[user] = device.id
    sent = {
        "user_me": async_mock_service(hass, "notify", "mobile_app_my_phone"),
        "user_dad": async_mock_service(hass, "notify", "mobile_app_dad_phone"),
    }
    return devices, sent


def _owned(devices: dict, owner: str | None) -> dict:
    return INCIDENT | {"owner_user_id": owner, "owner_device_ids": [devices[owner]] if owner else []}


async def test_route_goes_only_to_its_owner(hass: HomeAssistant, phones) -> None:
    devices, sent = phones
    await _automation(hass, notify_devices=list(devices.values()), user_actions=[])
    hass.bus.async_fire(EVENT_NEW, _owned(devices, "user_dad"))
    await hass.async_block_till_done()
    assert len(sent["user_dad"]) == 1
    assert sent["user_me"] == []


async def test_no_phones_picked_means_the_owners(hass: HomeAssistant, phones) -> None:
    devices, sent = phones
    await _automation(hass, user_actions=[])
    hass.bus.async_fire(EVENT_NEW, _owned(devices, "user_me"))
    await hass.async_block_till_done()
    assert len(sent["user_me"]) == 1 and sent["user_dad"] == []


async def test_route_nobody_owns_goes_to_every_phone(hass: HomeAssistant, phones) -> None:
    devices, sent = phones
    await _automation(hass, notify_devices=list(devices.values()), user_actions=[])
    hass.bus.async_fire(EVENT_NEW, INCIDENT)  # an older route: no owner fields at all
    hass.bus.async_fire(EVENT_CLEARED, _owned(devices, None))
    await hass.async_block_till_done()
    assert len(sent["user_me"]) == 2 and len(sent["user_dad"]) == 2


async def test_owner_filter_can_be_turned_off(hass: HomeAssistant, phones) -> None:
    devices, sent = phones
    await _automation(hass, notify_devices=list(devices.values()), only_owner=False, user_actions=[])
    hass.bus.async_fire(EVENT_NEW, _owned(devices, "user_dad"))
    await hass.async_block_till_done()
    assert len(sent["user_me"]) == 1 and len(sent["user_dad"]) == 1


async def test_owner_phone_not_in_this_automation_gets_nothing(hass: HomeAssistant, phones) -> None:
    """My automation lists my phone; Dad's route is not sent from it."""
    devices, sent = phones
    await _automation(hass, notify_devices=[devices["user_me"]], user_actions=[])
    hass.bus.async_fire(EVENT_DIGEST, _owned(devices, "user_dad") | {
        "reason": "evening_preview", "count": 1, "incidents": [INCIDENT],
    })  # fmt: skip
    await hass.async_block_till_done()
    assert sent["user_me"] == [] and sent["user_dad"] == []
