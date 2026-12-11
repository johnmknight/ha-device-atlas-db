# Contributing to Device Atlas

Thank you for helping make Device Atlas better! This guide explains how to contribute device patterns to the community database.

---

## 🎯 Two Ways to Contribute

### Option 1: Copy/Paste from HA UI (Easiest!)

1. **Add pattern locally** in Home Assistant
2. **Test** that it works for your device
3. **Click "Share to Community"** in the Device Atlas panel
4. **Copy the JSON**
5. **Create a GitHub issue** and paste the JSON
6. **We'll review and merge!**

**No git, no pull requests, no technical knowledge required!**

### Option 2: Direct PR (For Developers)

If you're comfortable with git and pull requests, you can contribute directly:

1. Fork the repository
2. Add your pattern to the appropriate category file
3. Test locally using the CLI tool
4. Submit a pull request
5. We'll review and merge!

---

## 📁 Pattern File Structure

Patterns are organized by category and manufacturer:

```
custom_components/device_atlas/data/
├── filters/           # Software/virtual device filters
│   ├── home-assistant.json
│   ├── software.json
│   └── ...
└── categories/        # Physical device patterns
    ├── display/
    │   ├── google.json
    │   ├── samsung.json
│   │   └── ...
    ├── printer/
    │   ├── hp.json
    │   ├── epson.json
    │   └── ...
    ├── lighting/
    └── ...
```

**One file per manufacturer** - This prevents merge conflicts!

---

## 📝 Pattern Format

Each manufacturer file contains a simple JSON structure:

```json
{
  "patterns": [
    "chromecast",
    "nest hub",
    "google tv"
  ]
}
```

**Pattern matching rules:**
- Lowercase only
- Partial matches (e.g., "chromecast" matches "Chromecast Ultra")
- Checked against device name, model, and manufacturer
- First match wins (order doesn't matter within a file)

---

## ✅ Pattern Best Practices

### DO:
✅ Use specific model identifiers: `"s20"`, `"w3131100"`
✅ Use common product names: `"chromecast"`, `"nest hub"`
✅ Use generic terms when appropriate: `"printer"`, `"hub"`
✅ Test locally before submitting

### DON'T:
❌ Use overly generic patterns: `"smart"`, `"device"`
❌ Include uppercase letters
❌ Include special characters (except hyphens)
❌ Duplicate patterns across files

---

## 🧪 Testing Patterns (For Developers)

If you're contributing via PR, test your patterns locally first:

```bash
# Clone the repository
git clone https://github.com/johnmknight/ha-device-atlas.git
cd ha-device-atlas

# Test a specific pattern file
python scripts/matcher.py --test-pattern custom_components/device_atlas/data/categories/printer/hp.json

# Validate all patterns
python scripts/matcher.py --validate-all
```

---

## 📤 Submission Examples

### Example 1: Single Device

**GitHub issue title:** "Add pattern: SwitchBot S20 Vacuum"

**Issue body:**
```json
{
  "category": "vacuum",
  "manufacturer": "switchbot",
  "patterns": [
    "s20",
    "vacuum",
    "w3131100"
  ]
}
```

### Example 2: Multiple Devices (Same Manufacturer)

**GitHub issue title:** "Add patterns: Aqara devices"

**Issue body:**
```json
{
  "category": "hub",
  "manufacturer": "aqara",
  "patterns": [
    "ch-c11e",
    "repeater",
    "zhwg12lm"
  ]
}
```

```json
{
  "category": "doorbell",
  "manufacturer": "aqara",
  "patterns": [
    "g410",
    "doorbell"
  ]
}
```

---

## 🔍 Review Process

1. **Submission** - You create GitHub issue with pattern JSON
2. **Community review** - Maintainers and community check patterns
3. **Testing** - Pattern tested against real devices
4. **Merge** - Pattern added to appropriate manufacturer file
5. **Release** - Included in next integration update

**Typical turnaround:** 1-3 days for simple patterns

---

## 📚 Category Guidelines

Not sure which category to use? Here are the guidelines:

- **Display** - Anything with a screen (TVs, monitors, tablets being used as displays)
- **Printer** - Printers, scanners, MFDs
- **Lighting** - Lights, dimmers, switches that control lights
- **Hub** - Bridges, gateways, coordinators (Zigbee, Z-Wave, etc.)
- **Switch** - Smart plugs, power strips (not controlling lights)
- **Sensor** - Environmental sensors, motion detectors
- **Camera** - Security cameras, webcams
- **Vacuum** - Robot vacuums, automated cleaners
- **Doorbell** - Video doorbells, smart doorbells
- **Lock** - Smart locks, electronic locks
- **Audio** - Speakers, soundbars, receivers
- **Network** - Routers, access points, switches
- **Weather** - Weather stations, outdoor sensors
- **Gaming** - Game consoles, controllers
- **Computer** - PCs, laptops, servers (physical machines)
- **Mobile** - Phones, tablets used as mobile devices
- **Appliance** - Smart appliances (fridges, washers, etc.)
- **Power** - UPS, power monitors, energy meters

**Still not sure?** Ask in the GitHub issue and we'll help!

---

## ❓ Questions?

- **Pattern not matching?** Check device name/model/manufacturer in HA
- **Which category?** Ask in a GitHub issue
- **Duplicate patterns?** We'll handle deduplication during review
- **Want to help review?** Join our community!

---

## 🙏 Thank You!

Every pattern contribution makes Device Atlas better for the entire Home Assistant community. Your help is appreciated!

---

## 📄 License

By contributing, you agree that your contributions will be licensed under the MIT License.
