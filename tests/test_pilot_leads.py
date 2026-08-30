# -*- coding: utf-8 -*-
"""
Tests for Pilot Lead CRM Capture (FastAPI + SQLite + CLI).
"""
import os
import sqlite3
import pytest
from fastapi.testclient import TestClient

from server.main import app, _DB_PATH

client = TestClient(app)


def test_submit_pilot_lead_success(tmp_path):
    payload = {
        "email": "jasmin@example.com",
        "name": "Jasmin",
        "company": "AutoAgent Labs",
        "use_case": "LangChain autonomous web scraper with loop protection",
    }
    resp = client.post("/pilot-lead", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["email"] == "jasmin@example.com"
    assert "id" in data


def test_submit_pilot_lead_invalid_email():
    payload = {
        "email": "notanemail",
        "name": "Bad",
    }
    resp = client.post("/pilot-lead", json=payload)
    assert resp.status_code == 422


def test_get_pilot_leads():
    resp = client.get("/pilot-leads")
    assert resp.status_code == 200
    data = resp.json()
    assert "leads" in data
    assert isinstance(data["leads"], list)
    assert data["count"] >= 1
