import logging

ORDERS = {}
log = logging.getLogger(__name__)


def cancel_order(order_id):
    try:
        ORDERS[order_id]["status"] = "cancelled"
    except KeyError:
        log.warning("order %s not found", order_id)
