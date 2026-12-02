"""Whose a route is, and which phones that means."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.vegvarsel.owners import EVERYONE, async_owner_options, clean_owner, owner_device_ids

from .helpers import DATEX_SITUATION_URL, ROUTE_ID, feed_without, mock_entry


@pytest.fixture(autouse=True)
def auto_enable(enable_custom_integrations):
    yield


def add_phone(hass: HomeAssistant, user_id: str, name: str) -> str:
    """A phone the Home Assistant app registered, signed in as this user."""
    entry = MockConfigEntry(domain="mobile_app", data={"user_id": user_id, "device_name": name}, title=name)
    entry.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={("mobile_app", name)}, name=name
    )
    return device.id


async def test_owner_devices_are_that_users_phones(hass: HomeAssistant) -> None:
    mine = add_phone(hass, "user_me", "My phone")
    my_tablet = add_phone(hass, "user_me", "My tablet")
    add_phone(hass, "user_dad", "Dad's phone")
    assert sorted(owner_device_ids(hass, "user_me")) == sorted([mine, my_tablet])
    assert owner_device_ids(hass, None) == []
    assert owner_device_ids(hass, "user_nobody") == []


def test_clean_owner() -> None:
    assert clean_owner("user_me") == "user_me"
    assert clean_owner(EVERYONE) is None
    assert clean_owner("") is None
    assert clean_owner(None) is None


async def test_owner_options_list_people_and_keep_unknown(hass: HomeAssistant, hass_admin_user) -> None:
    options = await async_owner_options(hass, "deleted_user")
    values = [o["value"] for o in options]
    assert values[0] == EVERYONE
    assert hass_admin_user.id in values
    assert values[-1] == "deleted_user"  # never dropped silently
    assert all(not u.system_generated for u in await hass.auth.async_get_users() if u.id in values)


async def test_events_say_whose_route_it_is(hass: HomeAssistant, aioclient_mock, tmp_path) -> None:
    hass.config.config_dir = str(tmp_path)
    aioclient_mock.get(DATEX_SITUATION_URL, text=feed_without())
    phone = add_phone(hass, "user_me", "My phone")
    add_phone(hass, "user_dad", "Dad's phone")
    entry = mock_entry(owner="user_me")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    payload = coordinator._route_payload(ROUTE_ID, coordinator.monitors[ROUTE_ID])
    assert payload["owner_user_id"] == "user_me"
    assert payload["owner_device_ids"] == [phone]


async def test_route_without_owner_has_none(hass: HomeAssistant, aioclient_mock, tmp_path) -> None:
    hass.config.config_dir = str(tmp_path)
    aioclient_mock.get(DATEX_SITUATION_URL, text=feed_without())
    entry = mock_entry()
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = entry.runtime_data
    payload = coordinator._route_payload(ROUTE_ID, coordinator.monitors[ROUTE_ID])
    assert payload["owner_user_id"] is None and payload["owner_device_ids"] == []
