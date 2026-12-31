"""Regression tests for Phase 3 fixes: batch shelf life, cancelled refill offers, delivery choices."""

from datetime import timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException

from service import tick
from test_lifecycle import END, START, rows
from test_lifecycle import case as case
from test_rc4 import login, post


def lot(case, batch, expiry, delta, reason="receipt"):
    pharmacy = login(case.tenant + "pharmacy")
    post(
        pharmacy,
        "inventory",
        dict(
            key=str(uuid4()),
            sku="ML-001",
            batch=batch,
            expiry=str(expiry),
            delta=delta,
            minimum=1,
            reason=reason,
        ),
    )


def test_batch_expiring_before_supply_is_not_reserved(case):
    lot(case, "Short", START + timedelta(days=10), 6, "opening")
    x = case.new((3, 18))
    tick()
    with pytest.raises(HTTPException) as error:
        x.item()
    assert error.value.status_code == 409
    assert not rows("select id from orders where item=%s", x.items()[0]["id"])
    assert case.stock() == 6
    assert x.items()[0]["status"] == "Offered"
    assert rows(
        "select available from stock_lots where tenant=%s and batch='Short'", case.tenant
    ) == [dict(available=6)]


def test_batch_must_cover_remaining_supply_and_refill(case):
    # Three days remain before the new 30-day pack starts.
    lot(case, "Edge", START + timedelta(days=33), 6, "opening")
    x = case.new((3, 18))
    tick()
    with pytest.raises(HTTPException) as error:
        x.item()
    assert error.value.status_code == 409
    assert not rows("select id from orders where item=%s", x.items()[0]["id"])
    lot(case, "Usable", START + timedelta(days=34), 1)
    assert rows("select batch from lot_reservations where order_id=%s", x.item()) == [
        dict(batch="Usable")
    ]


def test_long_batch_is_reserved_instead_of_short_batch(case):
    lot(case, "Short", START + timedelta(days=10), 6, "opening")
    lot(case, "Long", END, 2)
    x = case.new((3, 18))
    tick()
    order = x.item()
    assert rows("select batch from lot_reservations where order_id=%s", order) == [
        dict(batch="Long")
    ]
    assert rows(
        "select batch,available from stock_lots where tenant=%s order by batch", case.tenant
    ) == [dict(batch="Long", available=1), dict(batch="Short", available=6)]


def test_two_pack_supply_needs_batch_past_both_packs(case):
    # 45 days covers one 30-day pack, not the 60-day supply of two packs.
    lot(case, "OnePack", START + timedelta(days=45), 6, "opening")
    x = case.new((3, 18))
    tick()
    x.item("edit", quantity=2, slot="Morning")
    with pytest.raises(HTTPException) as error:
        x.item()
    assert error.value.status_code == 409
    lot(case, "TwoPacks", END, 2)
    order = x.item()
    assert rows("select batch from lot_reservations where order_id=%s", order) == [
        dict(batch="TwoPacks")
    ]


def test_patient_cancelled_refill_is_not_offered_again_immediately(case):
    x = case.new((3, 18))
    tick()
    order = x.item()
    x.act("patient", "cancel", order=order)
    assert rows("select status from orders where id=%s", order) == [dict(status="Cancelled")]
    assert case.stock() == 6
    item = x.items()[0]
    assert item["status"] == "Deferred"
    assert item["remind_after"] == START + timedelta(days=7)
    tick()
    assert x.items()[0]["status"] == "Deferred"
    case.day[0] = START + timedelta(days=6)
    tick()
    assert x.items()[0]["status"] == "Deferred"
    case.day[0] = START + timedelta(days=7)
    tick()
    assert x.items()[0]["status"] == "Offered"
    again = x.item()
    assert rows("select status from orders where id=%s", again) == [dict(status="Reserved")]


def test_pharmacy_cancel_returns_offer_when_due(case):
    x = case.new((3, 18))
    tick()
    order = x.item()
    x.act("pharmacy", "cancel", order=order)
    tick()
    assert x.items()[0]["status"] == "Offered"


def test_delivery_keeps_chosen_quantity_and_window(case):
    x = case.new((3, 18))
    tick()
    x.item("edit", quantity=2, slot="Evening")
    order = x.item()
    assert rows("select quantity,slot from orders where id=%s", order) == [
        dict(quantity=2, slot="Evening")
    ]
    x.act("pharmacy", "pack", order=order, text="Batch", expiry=END)
    x.act("ops", "dispatch", order=order)
    x.act("ops", "deliver", order=order)
    item = x.items()[0]
    assert item["status"] == "Scheduled"
    assert (item["quantity"], item["window_name"]) == (2, "Evening")
    assert item["depletion"] == START + timedelta(days=63)
    case.day[0] = item["depletion"] - timedelta(days=5)
    tick()
    assert x.items()[0]["status"] == "Offered"
    assert (x.items()[0]["quantity"], x.items()[0]["window_name"]) == (2, "Evening")
    second = x.item()
    assert rows("select quantity,slot from orders where id=%s", second) == [
        dict(quantity=2, slot="Evening")
    ]


def test_partial_delivery_keeps_chosen_quantity_and_window(case):
    x = case.new((3, 18))
    tick()
    x.item("edit", quantity=2, slot="Evening")
    order = x.item()
    x.act("pharmacy", "pack", order=order, text="Batch", expiry=END)
    x.act("ops", "dispatch", order=order)
    x.act("ops", "partial", order=order, quantity=1, text="One returned")
    item = x.items()[0]
    assert item["status"] == "On hold"
    assert (item["quantity"], item["window_name"]) == (2, "Evening")
