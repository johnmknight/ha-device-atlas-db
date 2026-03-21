# Device Atlas - Deployment & Demo Instructions (Updated 2025)

## Quick Deploy to Home Assistant (192.168.4.51)

### Method 1: Via Studio Code Server App (Recommended - 2026)

**Step 1: Install Studio Code Server** (if not already installed)
1. Go to **Settings → Apps** (new location in 2026)
2. Search for **"Studio Code Server"**
3. Click **Install**
4. After installation: **Start** the app
5. Enable **"Show in sidebar"** for easy access

**Step 2: Upload Integration Files**
1. Open **Studio Code Server** from HA sidebar
2. Navigate to `/config/custom_components/`
3. Create new folder: **device_atlas**
4. Upload/copy these files from `C:\Users\john_\dev\ha-device-atlas-db\custom_components\device_atlas\`:
   ```
   device_atlas/
   ├── __init__.py
   ├── manifest.json
   ├── config_flow.py
   ├── sensor.py
   ├── const.py
   ├── strings.json
   └── frontend/
       └── device-atlas-panel.js
   ```

**Step 3: Create Symlink for Pattern Data**
1. In Studio Code Server, open **Terminal** (Terminal menu or Ctrl+`)
2. Run:
   ```bash
   cd /config/custom_components/device_atlas
   ln -s ../../config data
   ```
3. Verify symlink: `ls -la data` should show `data -> ../../config`

**Step 4: Restart Home Assistant**
1. **Settings → System → Restart Home Assistant**
2. Wait for restart to complete (~30-60 seconds)

**Step 5: Install Integration**
1. **Settings → Devices & Services**
2. Click **+ ADD INTEGRATION** (bottom right)
3. Search for **"Device Atlas"**
4. Click to install (one-click setup, no config needed)
5. Integration installs and sensors are created

**Step 6: Access Panel**
- **Device Atlas** panel appears in sidebar (may need browser refresh)
- Click to see your categorized devices!

---

### Method 2: Via Samba Share (Alternative - 2026)

If you have Samba Share app installed:

1. **Map Network Drive** on Windows:
   - `\\192.168.4.51\config` (or `\\homeassistant.local\config`)
