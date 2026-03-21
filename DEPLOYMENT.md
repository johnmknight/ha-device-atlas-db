# Device Atlas - Deployment & Demo Instructions

## Quick Deploy to Home Assistant (192.168.4.51)

### Step 1: Copy Integration Files

SSH into your HA instance (or use File Editor add-on):

```bash
# Copy custom_components to HA config directory
scp -r custom_components/device_atlas user@192.168.4.51:/config/custom_components/

# OR if using File Editor:
# Upload the custom_components/device_atlas folder via HA interface
```

### Step 2: Restart Home Assistant

```bash
# Via SSH
ha core restart

# OR via UI:
# Settings → System → Restart Home Assistant
```

### Step 3: Install Integration

1. Go to **Settings → Devices & Services**
2. Click **+ ADD INTEGRATION**
3. Search for **"Device Atlas"**
4. Click to install (one-click setup, no config needed)

### Step 4: Access the Panel

After installation completes:
1. **Device Atlas** panel appears in left sidebar (below Settings)
2. Click it to see categorized devices

---

## What You'll See (Demo Features)

### 📊 Category Overview Screen
- Grid of category cards (display, printer, lighting, hub, etc.)
- Each card shows device count + category icon
- Click any card to drill into that category

### 🎯 Category × Room Filtering (THE KILLER FEATURE)
1. Room filter buttons appear if devices have areas assigned
2. Click a room → filters ALL categories to only show devices in that room
3. Click category card → see devices in that category AND room
4. Click "Clear" → back to all devices

### 📱 Device List View
- Click category card → see all devices in that category
- Each device card shows:
  - Device name
  - Manufacturer + Model
  - Room/Area (if assigned)
- Back button returns to category overview

### ⚠️ Unmatched Devices
- Separate section shows devices without patterns
- First 5 shown with "+ X more" indicator

---

## Demo Scenarios to Show Off

### Scenario 1: "Show me all displays in the office"
1. Click **display** category card
2. Click **Office** room filter
3. See: Kitchen display (Google Nest Hub), Office display (Google Nest Hub)

### Scenario 2: "What printers do I have?"
1. Click **printer** category card
2. See all 3 printers: HP LaserJet M14-M17, 2x Brother MFC-L2760DW
3. Each shows its location

### Scenario 3: "Filter everything to just the bedroom"
1. Click **Bedroom** room filter (without selecting a category first)
2. Category grid updates to show only categories with bedroom devices
3. Device counts reflect bedroom-only filtering

### Scenario 4: "What devices need patterns?"
1. Scroll to **Unmatched Devices** section
2. See devices like SwitchBot Hub 3, Aqara Doorbell, etc.
3. These are candidates for community contribution

---

## Expected Device Counts (Your HA Instance)

Based on matches.json from last run:

- **display**: 3 (Google Nest Hubs)
- **switch**: 5 (Deako Smart Switches)
- **lighting**: 12 (Hue + IKEA bulbs)
- **mobile**: 3 (Pixel phones, iPhone)
- **hub**: 3 (Hue Bridge, SwitchBot hubs)
- **printer**: 3 (HP, Brother models)
- **router**: 1 (eero Max 7)
- **doorbell**: 2 (Aqara)
- **climate**: 1 (Honeywell T6 Pro)
- **lock**: 1 (Kwikset HC620)
- **vacuum**: 1 (SwitchBot S20)

**Unmatched**: 11 devices (need patterns added)

---

## Troubleshooting

### Panel doesn't appear in sidebar
- Check HA logs: **Settings → System → Logs**
- Look for "Device Atlas panel registered" message
- Verify files copied correctly to `/config/custom_components/device_atlas/`

### No categories showing / all counts are 0
- Integration created sensors but pattern matching may have failed
- Check **Developer Tools → States** for `sensor.device_atlas_*` entities
- Verify `data/` symlink points to `config/` directory

### JavaScript errors in browser console
- Clear browser cache
- Hard refresh (Ctrl+Shift+R)
- Check browser console for specific errors

### Devices not showing in correct rooms
- Assign devices to areas in **Settings → Devices & Services → [Device] → Area**
- Refresh panel after assigning areas

---

## Next Steps After Demo

1. **Take Screenshots** - Capture category overview, device list, filtered views
2. **Test Automations** - Create category-based automation to prove the concept
3. **Add Private Pattern UI** - Form for users to add patterns (Phase 4)
4. **Push to GitHub** - Make repo public
5. **Post RFC** - Share with Home Assistant community

---

## Creating a Demo Automation

Show Category × Room power by creating an automation:

```yaml
alias: "Bedtime - Turn off all displays in bedroom"
trigger:
  - platform: time
    at: "22:00:00"
action:
  - service: homeassistant.turn_off
    target:
      entity_id: >
        {% set ns = namespace(entities=[]) %}
        {% for device in state_attr('sensor.device_atlas_display', 'devices') %}
          {% if device.area_id == 'bedroom' %}
            {% set ns.entities = ns.entities + [device.id] %}
          {% endif %}
        {% endfor %}
        {{ ns.entities }}
```

This automation:
- Triggers at 10 PM
- Gets ALL display devices from `sensor.device_atlas_display`
- Filters to only bedroom displays
- Turns them all off

**Result**: Add new bedroom display tomorrow → automation automatically includes it (no code changes!)

---

## File Structure on HA After Deploy

```
/config/
├── custom_components/
│   └── device_atlas/
│       ├── __init__.py
│       ├── manifest.json
│       ├── config_flow.py
│       ├── sensor.py
│       ├── const.py
│       ├── strings.json
│       ├── data/              # Symlink to config/
│       │   ├── filters/
│       │   └── categories/
│       └── frontend/
│           └── device-atlas-panel.js
```

Ready to deploy! 🚀
