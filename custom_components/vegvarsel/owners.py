"""Whose a route is: the Home Assistant user who added it, and that user's phones.

A route remembers the user who added it, so its alerts can go to that
person's phones only - in a household where everyone has their own routes,
nobody gets the others' commute. The phones are the Home Assistant app's
devices that user logged in with (the companion app registers each phone
under the user it was signed in as).
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.http import KEY_HASS_USER
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.http import current_request

# A route without an owner: its alerts go to every phone in the automation.
EVERYONE = "everyone"
MOBILE_APP = "mobile_app"


def request_user_id() -> str | None:
    """The user behind the web request being handled (a settings dialog), if any."""
    request = current_request.get()
    user = request.get(KEY_HASS_USER) if request is not None else None
    return user.id if user is not None and not user.system_generated else None


async def async_people(hass: HomeAssistant) -> list[dict[str, str]]:
    """The people a route can belong to: real, active users, by name."""
    users = await hass.auth.async_get_users()
    people = [{"id": u.id, "name": u.name or u.id} for u in users if u.is_active and not u.system_generated]
    return sorted(people, key=lambda p: p["name"].casefold())


async def async_owner_options(hass: HomeAssistant, current: str | None) -> list[dict[str, str]]:
    """Choices for the 'Alerts go to' field. A deleted owner stays listed as
    an id until changed, so saving the form never drops it silently."""
    options = [{"value": EVERYONE, "label": "Everyone"}]
    options += [{"value": p["id"], "label": p["name"]} for p in await async_people(hass)]
    if current and current != EVERYONE and all(o["value"] != current for o in options):
        options.append({"value": current, "label": current})
    return options


def clean_owner(value: Any) -> str | None:
    """A stored owner: a user id, or None for everyone."""
    return value if isinstance(value, str) and value and value != EVERYONE else None


def owner_device_ids(hass: HomeAssistant, user_id: str | None) -> list[str]:
    """The Home Assistant app devices (phones, tablets) this user is signed in on."""
    if not user_id:
        return []
    registry = dr.async_get(hass)
    devices: list[str] = []
    for entry in hass.config_entries.async_entries(MOBILE_APP):
        if entry.data.get("user_id") != user_id:
            continue
        devices.extend(d.id for d in dr.async_entries_for_config_entry(registry, entry.entry_id))
    return devices
