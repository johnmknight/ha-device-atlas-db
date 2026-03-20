#!/usr/bin/env python3
"""
HA Device Atlas Matcher

Queries Home Assistant's REST API, retrieves all registered devices,
and attempts to fuzzy-match them against the device atlas YAML database.

Usage:
    python matcher.py --ha-url http://homeassistant.local:8123 --token YOUR_TOKEN
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Dict, List, Optional
import requests
import yaml
from difflib import SequenceMatcher


def load_atlas_devices(devices_dir: Path) -> Dict[str, dict]:
    """Load all device entries from YAML files."""
    atlas = {}
    for yaml_file in devices_dir.glob("*.yaml"):
        with open(yaml_file, 'r', encoding='utf-8') as f:
            device = yaml.safe_load(f)
            if device and 'id' in device:
                atlas[device['id']] = device
    return atlas


def fetch_ha_devices(ha_url: str, token: str) -> List[dict]:
    """Fetch all devices from Home Assistant REST API."""
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json"
    }
    
    url = f"{ha_url.rstrip('/')}/api/config/device_registry/list"
    
    try:
        response = requests.get(url, headers=headers, timeout=10)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Error fetching devices from HA: {e}", file=sys.stderr)
        sys.exit(1)


def fuzzy_match_score(s1: str, s2: str) -> float:
    """Calculate similarity score between two strings (0.0 to 1.0)."""
    return SequenceMatcher(None, s1.lower(), s2.lower()).ratio()


def match_device(ha_device: dict, atlas: Dict[str, dict]) -> Optional[dict]:
    """
    Attempt to match an HA device to an atlas entry.
    
    Matching strategy:
    1. Exact manufacturer + model match
    2. Fuzzy manufacturer + model match (>0.8 similarity)
    3. Fuzzy manufacturer + name match (>0.75 similarity)
    
    Returns: (atlas_device, confidence_score) or None
    """
    ha_manufacturer = ha_device.get('manufacturer', '').strip()
    ha_model = ha_device.get('model', '').strip()
    ha_name = ha_device.get('name', '').strip()
    
    if not ha_manufacturer:
        return None
    
    best_match = None
    best_score = 0.0
    
    for device_id, atlas_device in atlas.items():
        atlas_mfr = atlas_device.get('manufacturer', '').strip()
        atlas_model = atlas_device.get('model', '').strip()
        
        # Strategy 1: Exact match
        if (ha_manufacturer.lower() == atlas_mfr.lower() and 
            ha_model.lower() == atlas_model.lower()):
            return {'device': atlas_device, 'confidence': 1.0, 'match_type': 'exact'}
        
        # Strategy 2: Fuzzy manufacturer + model
        mfr_score = fuzzy_match_score(ha_manufacturer, atlas_mfr)
        model_score = fuzzy_match_score(ha_model, atlas_model)
        combined_score = (mfr_score + model_score) / 2
        
        if combined_score > 0.8 and combined_score > best_score:
            best_score = combined_score
            best_match = {'device': atlas_device, 'confidence': combined_score, 'match_type': 'fuzzy_model'}
        
        # Strategy 3: Fuzzy manufacturer + name
        if ha_name:
            atlas_name = atlas_device.get('product_name', '')
            name_score = fuzzy_match_score(ha_name, atlas_name)
            combined_score = (mfr_score + name_score) / 2
            
            if combined_score > 0.75 and combined_score > best_score:
                best_score = combined_score
                best_match = {'device': atlas_device, 'confidence': combined_score, 'match_type': 'fuzzy_name'}
    
    return best_match


def main():
    parser = argparse.ArgumentParser(description='Match HA devices to device atlas')
    parser.add_argument('--ha-url', required=True, help='Home Assistant URL (e.g., http://homeassistant.local:8123)')
    parser.add_argument('--token', required=True, help='Long-lived access token')
    parser.add_argument('--devices-dir', default='../devices', help='Path to devices directory')
    parser.add_argument('--min-confidence', type=float, default=0.75, help='Minimum confidence threshold')
    parser.add_argument('--output', help='Output JSON file path')
    
    args = parser.parse_args()
    
    # Load atlas
    devices_dir = Path(__file__).parent / args.devices_dir
    if not devices_dir.exists():
        print(f"Error: Devices directory not found: {devices_dir}", file=sys.stderr)
        sys.exit(1)
    
    print(f"Loading device atlas from {devices_dir}...")
    atlas = load_atlas_devices(devices_dir)
    print(f"Loaded {len(atlas)} devices from atlas")
    
    # Fetch HA devices
    print(f"\nFetching devices from {args.ha_url}...")
    ha_devices = fetch_ha_devices(args.ha_url, args.token)
    print(f"Found {len(ha_devices)} devices in Home Assistant")
    
    # Match devices
    print(f"\nMatching devices (min confidence: {args.min_confidence})...\n")
    
    matches = []
    unmatched = []
    
    for ha_device in ha_devices:
        match_result = match_device(ha_device, atlas)
        
        if match_result and match_result['confidence'] >= args.min_confidence:
            matches.append({
                'ha_device': ha_device,
                'atlas_match': match_result['device'],
                'confidence': match_result['confidence'],
                'match_type': match_result['match_type']
            })
            print(f"✓ {ha_device.get('name', 'Unknown')} → {match_result['device']['product_name']} "
                  f"({match_result['confidence']:.2f}, {match_result['match_type']})")
        else:
            unmatched.append(ha_device)
            print(f"✗ {ha_device.get('name', 'Unknown')} ({ha_device.get('manufacturer', 'Unknown')} "
                  f"{ha_device.get('model', 'Unknown')}) - NO MATCH")
    
    # Summary
    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    print(f"Total devices: {len(ha_devices)}")
    print(f"Matched: {len(matches)} ({len(matches)/len(ha_devices)*100:.1f}%)")
    print(f"Unmatched: {len(unmatched)} ({len(unmatched)/len(ha_devices)*100:.1f}%)")
    
    # Output JSON if requested
    if args.output:
        output_data = {
            'matched': matches,
            'unmatched': unmatched,
            'stats': {
                'total': len(ha_devices),
                'matched_count': len(matches),
                'unmatched_count': len(unmatched),
                'match_rate': len(matches)/len(ha_devices) if ha_devices else 0
            }
        }
        with open(args.output, 'w') as f:
            json.dump(output_data, f, indent=2, default=str)
        print(f"\nResults written to {args.output}")


if __name__ == '__main__':
    main()
