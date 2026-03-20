#!/usr/bin/env python3
"""Test Home Assistant API endpoints to find device data"""
import requests
import json

HA_URL = "http://192.168.4.51:8123"
TOKEN = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiI4MmM1YTMyODkxZDE0M2M0YjE3NjM3NGQ2MDMxYmQyNyIsImlhdCI6MTc3NDAwNTY1OCwiZXhwIjoyMDg5MzY1NjU4fQ.3HeO0ZCOajrizIE6nkJ-Ivt8WCGdNdZR3gslz5DODrw"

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
