# Home Assistant Device Atlas

**Community-driven device categorization for Home Assistant**

A pattern-matching system that automatically categorizes smart home devices using external JSON configuration files. Designed for zero-conflict contributions and easy community maintenance.

## What It Does

Takes devices from your Home Assistant instance:
```
Name: "HP LaserJet M14-M17"
Manufacturer: "HP"
Model: "HP LaserJet M14-M17"
```

And categorizes them:
```json
{
  "category": "printer",
  "confidence": 1.0,
  "matched": true
}
```

## Key Features

✅ **Zero Merge Conflicts** - Each manufacturer owns their own JSON file  
✅ **No Code Changes** - Community contributors only edit JSON  
✅ **Pattern Priority System** - Specific patterns override generic ones  
✅ **Automatic Filtering** - Removes system components, apps, integrations  
✅ **18 Device Categories** - Lighting, climate, sensors, hubs, and more

## Quick Start

### Prerequisites
- Python 3.8+
- Home Assistant instance with API access

### Installation

```bash
git clone https://github.com/yourusername/ha-device-atlas-db.git
cd ha-device-atlas-db
pip install -r requirements.txt
```

### Run the Matcher

```bash
python scripts/matcher.py \
  --ha-url http://YOUR_HA_IP:8123 \
  --token YOUR_LONG_LIVED_ACCESS_TOKEN \
  --output matches.json
```

**Result:** `matches.json` contains all your physical devices with categories and match confidence.

## Architecture

### Directory Structure

```
ha-device-atlas-db/
├── config/                         # External JSON configuration
│   ├── filters/                    # Non-device patterns (5 files)
│   │   ├── home-assistant.json    # HA system components
│   │   ├── software.json          # Apps, plugins, add-ons
│   │   ├── services.json          # Servers, brokers
│   │   ├── virtual-entities.json  # Sun, weather, etc.
│   │   └── network-adapters.json  # BT/WiFi adapters
│   └── categories/                # Device categories (18 subdirs)
│       ├── display/
│       │   ├── google.json        # Nest Hub patterns
│       │   └── generic.json       # Generic display patterns
│       ├── printer/
│       │   ├── hp.json            # HP-specific patterns
│       │   ├── brother.json       # Brother-specific patterns
│       │   └── generic.json       # Generic printer patterns
│       └── ... (16 more categories)
├── scripts/
│   └── matcher.py                 # Main matching engine
├── devices/                       # YAML device atlas (future use)
└── docs/                          # Documentation
```

### How It Works

1. **Load Configuration** - Reads all JSON files from `config/`
   ```
   Loaded 27 filter patterns and 33 category files
   ```

2. **Fetch Devices** - Queries your Home Assistant API
   ```
   Found 67 devices in Home Assistant
   ```

3. **Filter Non-Devices** - Removes system components, apps, integrations
   ```
   Filtered out 37 non-physical devices
   Physical devices to match: 30
   ```

4. **Categorize** - Matches patterns in priority order
   ```
   [MATCH] HP LaserJet M14-M17 -> printer (1.00, exact)
   [MATCH] Nest Hub -> display (1.00, exact)
   [MATCH] Philips Hue Bridge -> hub (1.00, exact)
   ```

5. **Output Results** - Writes JSON with matches and categories

## Supported Categories

18 device categories with 39 manufacturer-specific pattern files:

| Category | Example Devices | Manufacturers |
|----------|----------------|---------------|
| **display** | Nest Hub, Echo Show | Google, Amazon, Generic |
| **printer** | LaserJet, OfficeJet | HP, Brother, Canon, Generic |
| **hub** | Hue Bridge, SmartThings | Philips, Samsung, Generic |
| **lighting** | Hue Bulbs, Tradfri | Philips, IKEA, Generic |
| **switch** | Smart Switches | Deako, Generic |
| **mobile** | Phones, Tablets | Apple, Google, Samsung, Generic |
| **router** | WiFi Routers | eero, Orbi, Generic |
| **climate** | Thermostats | Nest, Honeywell, Generic |
| **lock** | Smart Locks | Kwikset, Yale, Generic |
| **doorbell** | Video Doorbells | Ring, Aqara, Generic |
| **vacuum** | Robot Vacuums | iRobot, Roborock, Generic |
| **sensor** | Motion, Door, Temp | Various |
| **speaker** | Smart Speakers | Sonos, Google, Amazon |
| **camera** | Security Cameras | Ring, Arlo, Generic |
| **appliance** | Washer, Dryer, etc. | Various |
| **outlet** | Smart Plugs | Various |
| **garage** | Garage Openers | MyQ, Generic |
| **valve** | Water Valves | Various |

## Pattern Priority System

Patterns are matched in priority order (highest first):

| Priority | Use Case | Example |
|----------|----------|---------|
| **110** | Highly specific | Exact model numbers: "pixma-tr8620" |
| **100** | Category-specific | Product lines: "officejet", "laserjet" |
| **50** | Standard ← **Most files use this** | General keywords: "printer", "bulb" |
| **40** | Generic fallback | Manufacturer-only: files in `generic.json` |

**Why this matters:**  
"HP OfficeJet Pro 9015" will match:
1. Priority 100: `"officejet"` from `printer/hp.json` ✅
2. (Stops here, doesn't check lower priority patterns)

## Contributing

**We need your help to build comprehensive pattern coverage!**

The architecture is designed for **zero-conflict contributions**:
- Each manufacturer has their own JSON file
- HP contributor edits `printer/hp.json`
- Canon contributor edits `printer/canon.json`  
- Both PRs merge without conflicts! 🎉

See **[CONTRIBUTING.md](CONTRIBUTING.md)** for complete guide.

### Quick Contribution Example

**Adding a Canon Printer Pattern:**

1. Edit `config/categories/printer/canon.json`:
```json
{
  "category": "printer",
  "manufacturer": "Canon",
  "priority": 50,
  "version": "1.1",
  "maintainer": "your-github-username",
  "patterns": ["pixma", "maxify", "imageclass", "your-new-pattern"],
  "examples": ["Canon PIXMA TR8620"]
}
```

2. Test locally:
```bash
python scripts/matcher.py --ha-url http://YOUR_HA:8123 --token TOKEN
```

3. Submit PR (1 file changed, guaranteed no conflicts!)

## Future: HA Device Database Integration

Home Assistant is building an official device database (launching Q2 2026).  
When their API goes live, we'll:
- Import their exhaustive device list
- Auto-generate category files
- Validate patterns against real-world data

See **[docs/HA_DEVICE_DATABASE_RESEARCH.md](docs/HA_DEVICE_DATABASE_RESEARCH.md)** for details.

## Use Cases

- **UI Grouping** - Organize HA dashboards by device category
- **Device Discovery** - Identify unknown devices in your setup
- **Inventory Management** - Track what's in your smart home
- **Atlas Pre-Population** - Bootstrap device metadata for atlas contributions
- **Integration Testing** - Verify device categorization logic

## Example Output

```json
{
  "matched": [
    {
      "ha_device": {
        "name": "HP LaserJet M14-M17",
        "manufacturer": "HP",
        "model": "HP LaserJet M14-M17"
      },
      "category": "printer",
      "confidence": 1.0,
      "match_type": "exact"
    }
  ],
  "unmatched": [...],
  "stats": {
    "total": 30,
    "matched": 18,
    "unmatched": 12
  }
}
```

## Development

### Running Tests

```bash
# Test against your HA instance
python scripts/matcher.py --ha-url http://HA_IP:8123 --token TOKEN

# Check configuration loading
python scripts/matcher.py --ha-url http://HA_IP:8123 --token TOKEN --verbose
```

### Project Structure

- `config/` - All pattern files (community-editable)
- `scripts/matcher.py` - Main matching engine (loads patterns from JSON)
- `devices/` - YAML atlas (future use for manual device metadata)
- `docs/` - Additional documentation

## License

MIT License - See [LICENSE](LICENSE) for details

## Acknowledgments

- **Home Assistant** - For the amazing open-source smart home platform
- **Open Home Foundation** - For building the official device database
- **Contributors** - Everyone who adds patterns and improves categorization

## Links

- [Home Assistant](https://www.home-assistant.io/)
- [HA Device Database Initiative](https://www.home-assistant.io/blog/2026/02/02/about-device-database/)
- [Contributing Guide](CONTRIBUTING.md)
