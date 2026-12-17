"""Generate batch codes for stock received against Purchase Orders.

Batch codes for items received against a PurchaseOrder take the form:

    <SUPPLIER CODE>_<YYMMDD>_<INITIALS>_<PO REFERENCE>

e.g. SUP-004_260917_ABC_PO-0012

- SUPPLIER CODE: Value of a (configurable) parameter assigned to the supplier company
  (omitted if the supplier has no supplier code)
- YYMMDD: Date the items were received
- INITIALS: First letter of first name + first two letters of surname of the receiving user
- PO REFERENCE: Reference of the PurchaseOrder
"""

from __future__ import annotations

import logging
from datetime import datetime

from plugin import InvenTreePlugin
from plugin.mixins import EventMixin, SettingsMixin, ValidationMixin

from . import PLUGIN_VERSION

logger = logging.getLogger("inventree")

# Must match the max_length of the StockItem.batch field
BATCH_CODE_MAX_LENGTH = 100

# Event triggered when items are received against a PurchaseOrder
PO_ITEMS_RECEIVED_EVENT = "purchaseorderitem.received"


class POBatchCodes(EventMixin, SettingsMixin, ValidationMixin, InvenTreePlugin):
    """Generate batch codes for stock received against a PurchaseOrder."""

    # Plugin metadata
    TITLE = "PO Batch Codes"
    NAME = "POBatchCodes"
    SLUG = "po-batch-codes"
    DESCRIPTION = "Generate batch codes for stock received against Purchase Orders"
    VERSION = PLUGIN_VERSION

    # Additional project information
    AUTHOR = "Oliver Walters"
    WEBSITE = "https://github.com/schrodingersgat/inventree-po-batch-codes"
    LICENSE = "MIT"

    # Supported InvenTree versions
    MIN_VERSION = "1.7.0"

    SETTINGS = {
        "SUPPLIER_CODE_PARAMETER": {
            "name": "Supplier Code Parameter",
            "description": "Supplier parameter which provides the supplier code (e.g. SUP-004)",
            "model": "common.parametertemplate",
        },
        "GENERATE_ON_RECEIVE": {
            "name": "Generate On Receive",
            "description": "Assign a batch code to received items which do not have one",
            "validator": bool,
            "default": True,
        },
    }

    # ------------------------------------------------------------------
    # Batch code construction
    # ------------------------------------------------------------------

    def get_supplier_code(self, supplier) -> str | None:
        """Return the supplier code parameter value for the given supplier company."""
        from common.models import ParameterTemplate

        if supplier is None:
            return None

        template_id = self.get_setting("SUPPLIER_CODE_PARAMETER")

        if not template_id:
            logger.warning("POBatchCodes: SUPPLIER_CODE_PARAMETER not configured")
            return None

        template = ParameterTemplate.objects.filter(pk=template_id).first()

        if template is None:
            return None

        parameter = supplier.parameters.filter(template=template).first()

        if parameter is None:
            return None

        code = str(parameter.data or "").strip()

        return code or None

    @staticmethod
    def get_user_initials(user) -> str | None:
        """Return the initials for the given user.

        - Character 1 = first letter of first name
        - Characters 2 & 3 = first two letters of surname

        Non-letter characters (e.g. hyphens, apostrophes, spaces) are ignored.
        Falls back to the username if the user has no first / last name.
        """
        if user is None:
            return None

        first = "".join(c for c in (user.first_name or "") if c.isalpha())
        last = "".join(c for c in (user.last_name or "") if c.isalpha())

        if first and last:
            initials = first[:1] + last[:2]
        else:
            initials = "".join(c for c in (user.username or "") if c.isalnum())[:3]

        return initials.upper() or None

    def construct_batch_code(
        self, purchase_order, user, date: datetime | None = None
    ) -> str | None:
        """Construct a batch code for the given PurchaseOrder and receiving user.

        If the supplier has no supplier code, the supplier code prefix is omitted.

        Returns None if the initials of the receiving user cannot be determined.
        """
        from InvenTree.helpers import current_time, to_local_time

        if purchase_order is None:
            return None

        initials = self.get_user_initials(user)

        if not initials:
            return None

        supplier_code = self.get_supplier_code(purchase_order.supplier)

        if not supplier_code:
            logger.info(
                "POBatchCodes: No supplier code for supplier '%s' - prefix omitted",
                purchase_order.supplier,
            )

        # Audit timestamps are stored in UTC - convert to server time
        date = to_local_time(date) if date else current_time()

        parts = [
            supplier_code,
            date.strftime("%y%m%d"),
            initials,
            str(purchase_order.reference),
        ]

        batch = "_".join(part for part in parts if part)

        return batch[:BATCH_CODE_MAX_LENGTH]

    # ------------------------------------------------------------------
    # ValidationMixin - batch code generation (used by the web forms)
    # ------------------------------------------------------------------

    def get_request_user(self):
        """Return the authenticated user for the current request (if any).

        - InvenTree >= 1.8: ValidationMixin.get_current_user()
        - InvenTree 1.7: audit.context.get_request_actor()
        """
        if hasattr(self, "get_current_user"):
            return self.get_current_user()

        try:
            from audit.context import get_request_actor
        except ImportError:
            return None

        return get_request_actor()

    def generate_batch_code(self, **kwargs) -> str | None:
        """Generate a batch code for items being received against a PurchaseOrder.

        Only generates a batch code if a PurchaseOrder is explicitly provided.
        Otherwise returns None, so that other plugins (or the default
        batch code template) can provide a batch code instead.
        """
        from order.models import PurchaseOrder

        purchase_order = kwargs.get("purchase_order")

        if not isinstance(purchase_order, PurchaseOrder):
            return None

        return self.construct_batch_code(
            purchase_order, self.get_request_user(), kwargs.get("date")
        )

    # ------------------------------------------------------------------
    # EventMixin - assign batch codes to received items
    # ------------------------------------------------------------------

    def wants_process_event(self, event: str) -> bool:
        """Only process the 'items received' event for PurchaseOrders."""
        return event == PO_ITEMS_RECEIVED_EVENT and bool(
            self.get_setting("GENERATE_ON_RECEIVE")
        )

    def process_event(self, event: str, *args, **kwargs) -> None:
        """Assign a batch code to any received items which do not have one."""
        from order.models import PurchaseOrder
        from stock.models import StockItem

        order_id = kwargs.get("order_id")
        item_ids = kwargs.get("item_ids") or []

        if not order_id or not item_ids:
            return

        purchase_order = (
            PurchaseOrder.objects.filter(pk=order_id).select_related("supplier").first()
        )

        if purchase_order is None:
            return

        items = StockItem.objects.filter(
            pk__in=item_ids, purchase_order=purchase_order
        ).filter(batch__in=["", None])

        # The receiving user and timestamp are provided by the event (newer InvenTree versions)
        event_user = self.get_event_user(kwargs.get("user_id"))
        event_date = self.get_event_timestamp(kwargs.get("timestamp"))

        for item in items:
            user, date = event_user, event_date

            if user is None or date is None:
                # Fall back to the stock tracking (audit log) history
                audit_user, audit_date = self.get_receipt_info(item)
                user = user or audit_user
                date = date or audit_date

            if user is None:
                logger.warning(
                    "POBatchCodes: Could not determine receiving user for StockItem %s",
                    item.pk,
                )
                continue

            batch = self.construct_batch_code(purchase_order, user, date)

            if not batch:
                continue

            item.batch = batch
            item.save()

    @staticmethod
    def get_event_user(user_id):
        """Return the User matching the 'user_id' provided by the event (if any)."""
        from django.contrib.auth import get_user_model

        if not user_id:
            return None

        return get_user_model().objects.filter(pk=user_id).first()

    @staticmethod
    def get_event_timestamp(timestamp) -> datetime | None:
        """Decode the (ISO-8601, UTC) 'timestamp' provided by the event (if any)."""
        from django.utils.dateparse import parse_datetime

        if not timestamp:
            return None

        try:
            return parse_datetime(str(timestamp))
        except ValueError:
            logger.warning("POBatchCodes: Invalid event timestamp '%s'", timestamp)
            return None

    @staticmethod
    def get_receipt_info(item):
        """Return the (user, timestamp) of the 'received against PurchaseOrder' entry for a StockItem.

        Events are processed by the background worker (no request context),
        so the receiving user is taken from the stock tracking history.
        """
        from audit.models import AuditLogEntry
        from stock.status_codes import StockHistoryCode

        entry = (
            AuditLogEntry.objects.get_for_object(item)
            .filter(event_type=StockHistoryCode.RECEIVED_AGAINST_PURCHASE_ORDER.value)
            .select_related("actor")
            .order_by("-timestamp")
            .first()
        )

        if entry is None:
            return None, None

        return entry.actor, entry.timestamp
