# Home Assistant Device Atlas Database

A community-maintained semantic layer for Home Assistant's device registry. This database provides structured metadata about smart home devices — capabilities, protocols, physical attributes, energy specs, lifecycle information, and more — enabling protocol-agnostic device inventory, intelligent categorization, and enhanced automation.

## What Problem Does This Solve?

Home Assistant's device registry tracks *where* devices live (which integration) but not *what* they are in a structured, queryable way. You can't easily answer questions like:

- "Which of my devices support energy monitoring?"
- "Show me all battery-powered motion sensors"
- "Which devices are approaching end-of-life?"
- "What's the IP rating on my outdoor sensors?"

This atlas bridges that gap by providing rich semantic metadata that complements HA's existing registry.

## Database Structure

```
devices/              # YAML device entries (20 seed devices included)
schema/               # JSON Schema definition
scripts/              # Python matcher and validation tools
docs/                 # Documentation
.github/              # Issue templates for contributions
```

## Quick Start

### 1. Match Your Devices

```bash
pip install -r requirements.txt

python scripts/matcher.py \
  --ha-url http://homeassistant.local:8123 \
  --token YOUR_LONG_LIVED_ACCESS_TOKEN \
  --output matches.json
```

This queries your HA instance and attempts to fuzzy-match your devices against the atlas.

### 2. View Results

The matcher outputs:
- **Matched devices**: HA device → atlas entry with confidence score
- **Unmatched devices**: Candidates for contribution!

## Device Schema

Each device entry is a YAML file following this structure:

```yaml
id: manufacturer_model_slug
manufacturer: Acme Corp
model: SMART-123
product_name: Smart Widget Pro
category: sensor  # climate, lighting, security, sensor, switch, etc.
capabilities:
  - temperature
  - humidity
  - motion_detection
protocols:
  - zigbee
  - wifi
power_source: battery
physical_attributes:
  form_factor: wall_mounted
  ip_rating: IP54
energy:
  max_power_watts: 5
  measures_consumption: true
ha_integrations:
  - zha
  - mqtt
lifecycle:
  released: "2023-01-15"
firmware:
  update_mechanism: ota
links:
  manufacturer_page: https://example.com/product
notes: "Any quirks, setup tips, or compatibility notes"
last_updated: "2026-03-20"
```

Full schema: [schema/device-schema.json](schema/device-schema.json)

## Contributing a Device

Found an unmatched device? Contribute it!

1. **Create YAML file**: `devices/your_manufacturer_model.yaml`
2. **Follow the schema**: See examples in `devices/` directory
3. **Submit PR** or **Use the issue template**: Go to Issues → "Add Device to Atlas"

The community benefits from every contribution — even partial entries help!

## Use Cases

### Inventory & Discovery
- "Show me all battery-powered devices approaching low battery"
- "Which devices support Thread vs Zigbee?"
- "List outdoor-rated cameras and sensors"

### Automation Intelligence
- "Turn off all devices that measure > 50W when I leave"
- "Notify me when any device is past EOL date"
- "Group all RGB-capable lights for scene control"

### Onboarding
- Pre-fill device capabilities during HA setup
- Suggest appropriate integrations based on protocols
- Show known firmware issues before pairing

### Energy Management
- Identify high standby-power devices
- Track total energy monitoring coverage
- Suggest energy-efficient replacements

### Firmware & Lifecycle
- Alert when firmware has critical issues
- Track warranty/EOL dates
- Plan upgrade cycles

## Roadmap

- [x] **Phase 0**: Scaffold repository + seed data (20 devices)
- [x] **Phase 1**: Python matcher script
- [ ] **Phase 2**: HACS frontend panel (Home Intelligence Panel)
- [ ] **Phase 3**: Validation tools + CI/CD
- [ ] **Phase 4**: Community contribution workflow
- [ ] **Phase 5**: HA core integration proposal (RFC)

## Seed Data

20 devices covering major categories:
- **Lighting**: Philips Hue, Govee LED strips
- **Climate**: Ecobee thermostat
- **Sensors**: Aeotec MultiSensor, Aqara motion/leak/button
- **Locks**: Yale Assure
- **Switches**: TP-Link, Inovelli, Zooz, Eve Energy (Matter)
- **Cameras**: Wyze Cam v3, Nest Doorbell
- **Media**: Sonos One SL
- **Covers**: Chamberlain myQ, IKEA FYRTUR
- **Vacuum**: Roborock S7
- **Air Quality**: Sensibo Elements

## License

MIT — Community-maintained, vendor-neutral

## Related Projects

- [Home Assistant Architecture Discussions](https://github.com/home-assistant/architecture/discussions)
- [Open Home Foundation Device Database](https://github.com/openhomefoundation/device-database)

---

**Status**: Active development | **Contributors welcome** | **RFC coming soon**
