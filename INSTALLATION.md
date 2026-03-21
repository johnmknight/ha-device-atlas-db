# Device Atlas - Installation Guide

## ✅ Standard Installation (via HACS) - 3 Steps

### Prerequisites
- Home Assistant 2026.x or newer
- HACS installed ([Install HACS first](https://hacs.xyz/docs/use/download/download/) if you don't have it)

---

### Step 1: Add Custom Repository to HACS

1. Open **HACS** in your Home Assistant sidebar
2. Click the **⋮** menu (top right) → **Custom repositories**
3. Add repository:
   - **Repository**: `https://github.com/johnmknight/ha-device-atlas-db`
   - **Category**: Integration
4. Click **Add**

### Step 2: Install Device Atlas

1. In HACS, search for **"Device Atlas"**
2. Click **Download**
3. Click **Download** again to confirm
4. Restart Home Assistant (Settings → System → Restart)

### Step 3: Add Integration

1. Go to **Settings → Devices & Services**
2. Click **+ ADD INTEGRATION** (bottom right)
3. Search **"Device Atlas"**
4. Click to add (no configuration needed)
5. Done! Panel appears in sidebar

---

## 🎉 What You Get

**Device Atlas panel in sidebar** showing:
- Category overview with device counts
- Room/area filtering (Category × Room power)
- Device lists organized by type
- Unmatched devices section

**Category sensors** for automations:
- `sensor.device_atlas_display` (count + device list)
- `sensor.device_atlas_printer`
- `sensor.device_atlas_lighting`
- etc. (18 categories total)

---

## 🚀 Quick Example Automation

```yaml
alias: "Bedtime - Turn off bedroom displays"
trigger:
  - platform: time
    at: "22:00:00"
action:
  - service: homeassistant.turn_off
    target:
      entity_id: >
        {% for device in state_attr('sensor.device_atlas_display', 'devices') %}
          {% if device.area_id == 'bedroom' %}
            {{ device.id }}
          {% endif %}
        {% endfor %}
```

**Add new display tomorrow → automation includes it automatically!**

---

## 📚 Learn More

- **USER_CAPABILITIES.md** - What you can do with categorized devices
- **GitHub Issues** - Report bugs or request features
- **Contributing** - Add patterns for your devices

---

## ⚠️ Troubleshooting

**Integration doesn't appear after restart:**
- Clear browser cache (Ctrl+Shift+R)
- Check **Settings → System → Logs** for errors

**Panel doesn't show:**
- Verify integration is installed: Settings → Devices & Services
- Hard refresh browser

**No devices categorized:**
- Patterns are community-contributed
- Add private patterns in panel UI (coming soon)
- Contribute patterns via GitHub

---

That's it! Standard HACS installation - no manual file copying required.
