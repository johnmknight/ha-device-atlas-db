#!/usr/bin/env python3
"""Test Home Assistant API endpoints to find device data"""
import requests
import json

import os

# Never hardcode these. Set HA_URL and HA_TOKEN in the environment.
HA_URL = os.environ["HA_URL"]
TOKEN = os.environ["HA_TOKEN"]

headers = {
    "Authorization": f"Bearer {TOKEN}",
    "Content-Type": "application/json"
}

# Try different endpoints
endpoints = [
    ("/api/config/device_registry/list", "GET"),
    ("/api/config/device_registry/list", "POST"),
    ("/api/config/entity_registry/list", "GET"),
    ("/api/config/entity_registry/list", "POST"),
