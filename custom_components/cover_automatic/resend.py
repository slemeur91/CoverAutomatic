"""Commands sent again although the cover seems to be in place.

Some covers never report their real position: Home Assistant shows the last
position it asked for. After a move with their remote, a cover believed to be
at its target would never be commanded. With the cover option always_send,
its position is sent once each time its order changes (another winning rule or
target) or when the automation takes the cover back (end of a pause, window
lock, venting or wind protection) -- never at every cycle, which would undo
each use of the remote. The resend service does it on request, for any cover.

Mixin of CoverAutomaticCoordinator: it uses the coordinator's attributes."""
from __future__ import annotations

from typing import Any

from .coordinator_common import _UNUSABLE_STATES
from .models import CoverStatus

# What the rules ask of a cover: (winning rule id, raw target position)
Order = tuple[str | None, int]


class ResendMixin:
    """Commands sent again although the cover seems to be in place."""

    def _orders(self) -> dict[str, Order | None]:
        """Last order handled per cover; None: to send once driven again."""
        return self._runtime_dict("_applied_orders")

    def _release_order(self, entity_id: str) -> None:
        """The rules do not drive the cover (any more): its next order is new."""
        self._orders()[entity_id] = None
        self._runtime_dict("_vent_sent").pop(entity_id, None)
        self._drop_resend(entity_id)

    def _drop_resend(self, entity_id: str) -> None:
        """Forget a resend request: not possible now, never sent hours later."""
        self._runtime_set("_resend_requested").discard(entity_id)

    def _must_send(self, entity_id: str, cover_raw: dict[str, Any], order: Order) -> bool:
        """Whether the order is sent even if the cover seems to be in place."""
        # Raw position just sent when the vent opened (_raise_to_vent_floor)
        vent_sent = self._runtime_dict("_vent_sent").pop(entity_id, None)
        if entity_id in self._runtime_set("_resend_requested"):
            return True
        orders = self._orders()
        if not cover_raw.get("always_send"):
            orders.pop(entity_id, None)
            return False
        # First order seen (Home Assistant start, option just enabled): taken
        # as already sent, so that a restart does not move every cover
        if entity_id not in orders:
            orders[entity_id] = order
            return False
        if entity_id in self._post_protective_exit:
            return True
        if order[1] == vent_sent:  # already sent: not twice
            orders[entity_id] = order
        return orders[entity_id] != order

    def _order_sent(self, entity_id: str, order: Order) -> None:
        """Remember an order just sent (see _must_send)."""
        self._orders()[entity_id] = order
        self._drop_resend(entity_id)

    def resend(self, entity_ids: list[str] | None = None) -> dict[str, list[str]]:
        """Send the position of the covers' rule again at the next apply cycle.

        Without entity_ids: every cover with the option always_send. Refused
        for a cover the rules do not drive now (paused, manual, window lock,
        wind protection), unavailable or without a position to send.
        """
        covers = self.storage.covers
        if entity_ids is None:
            targets = [e for e, cover in covers.items() if cover.always_send]
        else:
            targets = [e for e in entity_ids if e in covers]
        data = (self.data or {}).get("covers") or {}
        result: dict[str, list[str]] = {"resent": [], "refused": []}
        for entity_id in targets:
            live = data.get(entity_id) or {}
            status = self._cover_states.get(entity_id, CoverStatus.AUTO)
            driven = status in (CoverStatus.AUTO, CoverStatus.VENTING) or (
                live.get("safety") is True and status != CoverStatus.LOCKED
            )
            state = self.hass.states.get(entity_id)
            available = state is not None and state.state not in _UNUSABLE_STATES
            if driven and available and live.get("target_position") is not None:
                self._runtime_set("_resend_requested").add(entity_id)
                result["resent"].append(entity_id)
            else:
                result["refused"].append(entity_id)
        return result
