"""The same work as the Go receiver, but one transaction for each event.

Only for the comparison in ADR 2. The app itself has no such route.
"""

import hmac
import json
import os
from pathlib import Path

from flask import Flask, jsonify, request
from jsonschema import Draft202012Validator
from sqlalchemy import insert, select
from sqlalchemy.dialects.postgresql import insert as insert_new

from app.demand.models import Community, DemandEvent, OutboxEntry, PersonCode
from app.extensions import db
from config import Config


CONTRACT = Path(__file__).with_name("demand-event.schema.json")
SECRET = "Bearer " + os.environ["EVENTS_SERVICE_SECRET"]

validator = Draft202012Validator(json.loads(CONTRACT.read_text()))
app = Flask(__name__)
app.config.from_object(Config)
db.init_app(app)


@app.post("/internal/events")
def save():
    if not hmac.compare_digest(
        request.headers.get("Authorization", ""), SECRET
    ):
        return jsonify(status="unauthorized"), 401

    event = request.get_json()

    if not validator.is_valid(event):
        return jsonify(status="refused"), 422

    community = db.session.scalar(
        select(Community)
        .join(PersonCode, PersonCode.code == event["person_code"])
        .where(Community.id == event["community_id"])
    )

    if community is None:
        return jsonify(status="ignored"), 200

    added = db.session.scalar(
        insert_new(DemandEvent)
        .values(is_synthetic=community.is_synthetic, **event)
        .on_conflict_do_nothing(index_elements=[DemandEvent.id])
        .returning(DemandEvent.id)
    )

    if added is not None:
        db.session.execute(insert(OutboxEntry).values(event_id=added))

    db.session.commit()

    return jsonify(status="accepted"), 201 if added else 200
