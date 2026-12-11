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


def load_filters(config_dir: Path) -> List[str]:
    """Load all filter patterns from JSON files in config/filters/."""
    filters = []
    filters_dir = config_dir / 'filters'
    
    if not filters_dir.exists():
        return []
    
    for json_file in filters_dir.glob('*.json'):
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                filters.extend(data.get('patterns', []))
        except Exception as e:
            print(f"Warning: Failed to load filter {json_file.name}: {e}", file=sys.stderr)
    
    return filters


def load_category_patterns(config_dir: Path) -> List[Dict]:
    """Load all category patterns from JSON files in config/categories/."""
    categories = []
    categories_dir = config_dir / 'categories'
    
    if not categories_dir.exists():
        return []
    
    # Load all JSON files recursively
    for json_file in categories_dir.glob('**/*.json'):
        try:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
                
                # Get category name from data or parent directory
                category_name = data.get('category', json_file.parent.name)
                
                categories.append({
                    'name': category_name,
                    'patterns': data.get('patterns', []),
                    'priority': data.get('priority', 50),
                    'source_file': json_file.name,
                    'manufacturer': data.get('manufacturer', 'generic')
                })
        except Exception as e:
            print(f"Warning: Failed to load category {json_file.name}: {e}", file=sys.stderr)
    
    # Sort by priority (higher first)
    return sorted(categories, key=lambda x: x['priority'], reverse=True)


def load_atlas_devices(devices_dir: Path) -> Dict[str, dict]:
    """Load all device entries from YAML files."""
    atlas = {}
    for yaml_file in devices_dir.glob("*.yaml"):
        # Skip template files
        if yaml_file.stem.startswith('_'):
            continue
        with open(yaml_file, 'r', encoding='utf-8', errors='ignore') as f:
            device = yaml.safe_load(f)
            if device and 'id' in device:
                atlas[device['id']] = device
    return atlas


def fetch_ha_devices(ha_url: str, token: str) -> List[dict]:
    """Fetch all devices from Home Assistant WebSocket API."""
    import websocket
    import json as json_lib
    
    # Convert HTTP URL to WebSocket URL
    ws_url = ha_url.replace('http://', 'ws://').replace('https://', 'wss://').rstrip('/') + '/api/websocket'
    
    try:
        ws = websocket.create_connection(ws_url, timeout=10)
        
        # Receive auth_required message
        auth_required = json_lib.loads(ws.recv())
        if auth_required.get('type') != 'auth_required':
            raise Exception(f"Expected auth_required, got: {auth_required}")
        
        # Send auth message
        ws.send(json_lib.dumps({"type": "auth", "access_token": token}))
        
        # Receive auth response
        auth_result = json_lib.loads(ws.recv())
        if auth_result.get('type') != 'auth_ok':
            raise Exception(f"Authentication failed: {auth_result}")
        
        # Request device registry list
        ws.send(json_lib.dumps({"id": 1, "type": "config/device_registry/list"}))
        
        # Receive device list
        response = json_lib.loads(ws.recv())
        
        ws.close()
        
        if not response.get('success'):
            raise Exception(f"Device list request failed: {response}")
        
        return response.get('result', [])
        
    except Exception as e:
        print(f"Error fetching devices from HA WebSocket: {e}", file=sys.stderr)
        sys.exit(1)


def fuzzy_match_score(s1: str, s2: str) -> float:
    """Calculate similarity score between two strings (0.0 to 1.0)."""
    return SequenceMatcher(None, s1.lower(), s2.lower()).ratio()




def is_physical_device(ha_device: dict, filter_patterns: List[str]) -> bool:
    """
    Filter out non-physical devices using loaded filter patterns.
    
    Returns True if device appears to be actual hardware, False if it's software/virtual.
    """
    manufacturer = (ha_device.get('manufacturer') or '').strip()
    model = (ha_device.get('model') or '').strip()
    name = (ha_device.get('name') or '').strip()
    
    # Combine all fields for pattern matching
    combined = f"{manufacturer} {model} {name}".lower()
    
    # Check against loaded filter patterns
    for pattern in filter_patterns:
        if pattern.lower() in combined:
            return False
    
    # Special case: Manufacturer is None or empty -> likely not a physical device
    if not manufacturer or manufacturer.lower() in ['none', 'unknown']:
        return False
    
    # If it passed all filters, it's likely a physical device
    return True


def infer_device_category(ha_device: dict, category_data: List[Dict]) -> Optional[str]:
    """
    Infer device category using loaded category patterns.
    
    Returns: category string or None
    """
    name = (ha_device.get('name') or '').lower()
    model = (ha_device.get('model') or '').lower()
    manufacturer = (ha_device.get('manufacturer') or '').lower()
    
    # Combine all fields for pattern matching
    combined = f"{name} {model} {manufacturer}"
    
    # Check patterns in priority order (already sorted by load_category_patterns)
    for category_info in category_data:
        for pattern in category_info['patterns']:
            if pattern.lower() in combined:
                return category_info['name']
    
    # If no pattern matched, return None (unknown category)
    return None


def match_device(ha_device: dict, atlas: Dict[str, dict]) -> Optional[dict]:
    """
    Attempt to match an HA device to an atlas entry.
    
    Matching strategy:
    1. Exact manufacturer + model match
    2. Fuzzy manufacturer + model match (>0.8 similarity)
    3. Fuzzy manufacturer + name match (>0.75 similarity)
    
    Returns: (atlas_device, confidence_score) or None
    """
    ha_manufacturer = (ha_device.get('manufacturer') or '').strip()
    ha_model = (ha_device.get('model') or '').strip()
    ha_name = (ha_device.get('name') or '').strip()
    
    if not ha_manufacturer:
        return None
    
    best_match = None
    best_score = 0.0
    
    for device_id, atlas_device in atlas.items():
        atlas_mfr = str(atlas_device.get('manufacturer', '')).strip()
        atlas_model = str(atlas_device.get('model', '')).strip()
        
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
    
    # Load configuration files
    config_dir = Path(__file__).parent.parent / 'custom_components' / 'device_atlas' / 'data'
    
    print(f"Loading configuration from {config_dir}...")
    filter_patterns = load_filters(config_dir)
    category_data = load_category_patterns(config_dir)
    print(f"Loaded {len(filter_patterns)} filter patterns and {len(category_data)} category files")
    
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

    # Filter out non-physical devices
    physical_devices = [d for d in ha_devices if is_physical_device(d, filter_patterns)]
    filtered_count = len(ha_devices) - len(physical_devices)
    print(f"Filtered out {filtered_count} non-physical devices (apps, integrations, system components)")
    print(f"Physical devices to match: {len(physical_devices)}")
    ha_devices = physical_devices  # Replace with filtered list
    
    # Match devices
    print(f"\nMatching devices (min confidence: {args.min_confidence})...\n")
    
    matches = []
    unmatched = []
    
    for ha_device in ha_devices:
        # Infer device category
        inferred_category = infer_device_category(ha_device, category_data)
        
        match_result = match_device(ha_device, atlas)
        
        if match_result and match_result['confidence'] >= args.min_confidence:
            matches.append({
                'ha_device': ha_device,
                'inferred_category': inferred_category,
                'atlas_match': match_result['device'],
                'confidence': match_result['confidence'],
                'match_type': match_result['match_type']
            })
            print(f"[MATCH] {ha_device.get('name', 'Unknown')} -> {match_result['device']['product_name']} "
                  f"({match_result['confidence']:.2f}, {match_result['match_type']}) [{inferred_category or 'unknown'}]")
        else:
            unmatched.append({
                **ha_device,
                'inferred_category': inferred_category
            })
            print(f"[NO MATCH] {ha_device.get('name', 'Unknown')} ({ha_device.get('manufacturer', 'Unknown')} "
                  f"{ha_device.get('model', 'Unknown')}) [{inferred_category or 'unknown'}]")
    
    # Summary
    print(f"\n{'='*60}")
    print(f"SUMMARY")
    print(f"{'='*60}")
    print(f"Total devices: {len(ha_devices)}")
    if ha_devices:
        print(f"Matched: {len(matches)} ({len(matches)/len(ha_devices)*100:.1f}%)")
        print(f"Unmatched: {len(unmatched)} ({len(unmatched)/len(ha_devices)*100:.1f}%)")
    else:
        print("No devices found in Home Assistant")
    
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
