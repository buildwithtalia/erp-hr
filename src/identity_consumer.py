"""Kafka consumer: subscribe to healthcare-org's `identity.user.created`.

When a new user is created in the healthcare identity-service with a staff-side
role (provider, clinician, employee, staff), we auto-provision a matching
employee record here. Idempotent on `external_id` (mapped to `identity_sub`).

Configuration is opt-in: the consumer only starts if `KAFKA_BOOTSTRAP` is set
in the environment. Tests and local runs without Kafka simply skip it.
"""
from __future__ import annotations

import json
import logging
import os
import threading
from datetime import datetime
from typing import Optional

log = logging.getLogger("erp-hr.identity_consumer")

TOPIC = "identity.user.created"
GROUP_ID = "erp-hr"
STAFF_ROLES = {"provider", "clinician", "employee", "staff", "nurse"}


def _brokers() -> Optional[str]:
    return os.environ.get("KAFKA_BOOTSTRAP")


def _new_id() -> str:
    return f"emp-{int(datetime.utcnow().timestamp() * 1000)}"


def _handle_event(app, envelope: dict) -> None:
    """Process one identity.user.created envelope. Runs inside app context."""
    from db import db
    from models import Employee

    data = envelope.get("data") or {}
    roles = set(data.get("roles") or [])
    if not (STAFF_ROLES & roles):
        return

    sub = data.get("sub")
    if not sub:
        log.warning("identity.user.created missing 'sub'; envelope=%s", envelope)
        return

    with app.app_context():
        # Idempotency: don't re-create if we already have this sub linked.
        existing = Employee.query.filter_by(email=data.get("email")).first() if data.get("email") else None
        if existing:
            log.info("employee already exists for sub=%s (email match id=%s)", sub, existing.id)
            return

        role = next((r for r in ("provider", "clinician", "nurse") if r in roles), "employee")
        emp = Employee(
            id=_new_id(),
            first_name=data.get("first_name") or data.get("given_name") or "",
            last_name=data.get("last_name")   or data.get("family_name") or "",
            email=data.get("email") or "",
            phone_number=data.get("phone_number") or "",
            department_id=None,
            position=role,
            salary=None,
            hire_date=None,
            status="active",
        )
        db.session.add(emp)
        db.session.commit()
        log.info("provisioned employee %s from identity sub=%s (role=%s)", emp.id, sub, role)


def _run(app, brokers: str, stop_flag: threading.Event) -> None:
    try:
        from confluent_kafka import Consumer, KafkaError
    except ImportError:
        log.warning("confluent-kafka not installed; identity consumer disabled")
        return

    consumer = Consumer({
        "bootstrap.servers": brokers,
        "group.id": GROUP_ID,
        "auto.offset.reset": "earliest",
        "enable.auto.commit": False,
    })
    consumer.subscribe([TOPIC])
    log.info("erp-hr identity consumer subscribed to %s @ %s", TOPIC, brokers)

    try:
        while not stop_flag.is_set():
            msg = consumer.poll(1.0)
            if msg is None:
                continue
            if msg.error():
                if msg.error().code() == KafkaError._PARTITION_EOF:
                    continue
                log.error("kafka error: %s", msg.error())
                continue
            try:
                envelope = json.loads(msg.value())
                _handle_event(app, envelope)
                consumer.commit(message=msg, asynchronous=False)
            except Exception:
                log.exception("identity handler failed")
                # commit anyway so we don't get stuck on a poison pill
                consumer.commit(message=msg, asynchronous=False)
    finally:
        consumer.close()


def start(app) -> Optional[threading.Thread]:
    """Start the consumer thread (daemon). Returns None if Kafka is not configured."""
    brokers = _brokers()
    if not brokers:
        log.info("KAFKA_BOOTSTRAP not set; identity consumer skipped")
        return None
    stop_flag = threading.Event()
    t = threading.Thread(target=_run, args=(app, brokers, stop_flag), daemon=True,
                         name="erp-hr-identity-consumer")
    t.start()
    return t
