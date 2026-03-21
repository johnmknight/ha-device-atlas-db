# Home Assistant Device Atlas

**Intelligent device categorization for Home Assistant**

Device Atlas is a community-driven categorization system that organizes your Home Assistant devices by type (displays, printers, lighting, hubs, etc.) with support for local pattern overrides and optional community contribution.

---

## 🎯 What It Does

- **Categorizes devices** - Automatically organizes your HA devices into meaningful categories
- **Local patterns** - Add your own device patterns without touching GitHub
- **Community patterns** - Benefit from community-contributed device support
- **Two-tier system** - Private patterns take precedence over public patterns
- **Simple contribution** - Share your working patterns via copy/paste

---

## 📦 Installation

### Via HACS (Recommended)

1. Open HACS in Home Assistant
2. Go to "Integrations"
3. Click "+ Explore & Download Repositories"
4. Search for "Device Atlas"
5. Click "Download"
6. Restart Home Assistant
7. Go to Configuration → Integrations
8. Click "+ Add Integration"
9. Search for "Device Atlas"
10. Follow the setup wizard

### Manual Installation

1. Download the latest release from GitHub
2. Copy `custom_components/device_atlas` to your `config/custom_components/` directory
3. Restart Home Assistant
4. Add the integration via Configuration → Integrations

---

## 🚀 Usage

### Viewing Categorized Devices

After installation, a "Device Atlas" panel appears in your Home Assistant sidebar:

- ✅ **Categorized devices** - See all devices organized by type
- ❓ **Unmatched devices** - Devices that need patterns added
- 📊 **Category breakdown** - Visual summary of device distribution

### Adding Local Patterns (No GitHub Required!)

1. Click on an unmatched device
2. Click "Add Pattern Locally"
3. Select category and enter patterns
4. Save → Device categorized immediately!

**Your patterns are stored locally and take precedence over public patterns.**

### Optional: Share Patterns with Community

1. View your private patterns
2. Click "Share to Community"
3. Copy the generated JSON
4. Paste into a GitHub issue
5. Community reviews and merges
6. Everyone benefits!

**No GitHub automation - just simple copy/paste when ready to share.**

---

## 📋 Supported Categories

- 📺 **Display** - TVs, monitors, smart displays
- 🖨️ **Printer** - Printers, scanners, multifunction devices
- 💡 **Lighting** - Smart lights, switches, dimmers
- 📱 **Mobile** - Phones, tablets
- 🔌 **Hub** - Smart home hubs, bridges, gateways
- 🔌 **Switch** - Smart switches, plugs
- 🌡️ **Sensor** - Temperature, humidity, motion sensors
- 🚪 **Doorbell** - Video doorbells, door sensors
- 🔒 **Lock** - Smart locks
- 📹 **Camera** - Security cameras, webcams
- 🧹 **Vacuum** - Robot vacuums
- 🌐 **Network** - Routers, access points, network devices
- 🎮 **Gaming** - Game consoles, controllers
- 🎵 **Audio** - Speakers, soundbars, audio receivers
- ⚡ **Power** - UPS, power monitors
- 🌦️ **Weather** - Weather stations
- 💻 **Computer** - Desktops, laptops, servers
- 🏠 **Appliance** - Smart appliances

---

## 🏗️ Architecture

### Two-Tier Pattern System

**Public Patterns** (Community-maintained)
- Bundled with integration from GitHub
- Updated when integration updates
- Read-only for end users

**Private Patterns** (User-created)
- Created in HA UI
- Stored locally in your HA configuration
- Takes precedence over public patterns
- Optional sharing to community

### Pattern Precedence

1. **Private patterns** checked first (your local overrides)
2. **Public patterns** checked second (community-maintained)
3. **Unmatched** if no pattern found

---

## 🤝 Contributing

Want to add support for more devices? See [CONTRIBUTING.md](CONTRIBUTING.md) for details.

**Quick contribution workflow:**
1. Add pattern locally in HA UI
2. Test that it works for your device
3. Click "Share to Community" → Copy JSON
4. Create GitHub issue with the JSON
5. Community reviews and merges

---

## 📊 Project Status

- ✅ **Pattern Database**: 44 manufacturer files, 18 categories, 5 filters
- 🚧 **HA Integration**: In active development
- 📝 **Documentation**: Complete
- 🌍 **Community**: Just getting started!

---

## 📄 License

MIT License - See [LICENSE](LICENSE) for details

---

## 🙏 Acknowledgments

Built for the Home Assistant community with ❤️

**Pattern Database Status:** Ready for production
**Integration Status:** Alpha (basic functionality working)
