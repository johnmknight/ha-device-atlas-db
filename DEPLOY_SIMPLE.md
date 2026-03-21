# SIMPLIFIED DEPLOYMENT GUIDE - Device Atlas

## Files You Need to Copy

**Source folder on your PC:**
`C:\Users\john_\dev\ha-device-atlas-db\custom_components\device_atlas\`

**Destination on Home Assistant:**
`/config/custom_components/device_atlas/`

---

## Step-by-Step: Copy Files to Home Assistant

### Method: Using Studio Code Server Web Interface

**1. Open Home Assistant in Browser**
- Go to: `http://192.168.4.51:8123`
- Log in

**2. Install Studio Code Server (if not installed)**
- Go to: **Settings → Apps**
- Search: **Studio Code Server**
- Click **Install**, then **Start**
- Enable **Show in sidebar**

**3. Open Studio Code Server**
- Click **Studio Code Server** in left sidebar
- File browser opens showing `/config/` directory

**4. Create device_atlas Folder**
- In file browser: Navigate to `/config/custom_components/`
- If `custom_components` folder doesn't exist: Create it
- Inside `custom_components`: Right-click → **New Folder** → Name it `device_atlas`

**5. Create frontend Subfolder**
- Inside `/config/custom_components/device_atlas/`: Create subfolder named `frontend`

**6. Copy Files (7 files total)**

**Copy these 6 files** from your PC to `/config/custom_components/device_atlas/`:

From `C:\Users\john_\dev\ha-device-atlas-db\custom_components\device_atlas\`:
- `__init__.py` → Upload to `/config/custom_components/device_atlas/__init__.py`
- `manifest.json` → Upload to `/config/custom_components/device_atlas/manifest.json`
- `config_flow.py` → Upload to `/config/custom_components/device_atlas/config_flow.py`
- `sensor.py` → Upload to `/config/custom_components/device_atlas/sensor.py`
- `const.py` → Upload to `/config/custom_components/device_atlas/const.py`
- `strings.json` → Upload to `/config/custom_components/device_atlas/strings.json`

**Copy 1 file to frontend subfolder**:

From `C:\Users\john_\dev\ha-device-atlas-db\custom_components\device_atlas\frontend\`:
- `device-atlas-panel.js` → Upload to `/config/custom_components/device_atlas/frontend/device-atlas-panel.js`

**How to Upload Each File:**
- In Studio Code Server: Right-click on destination folder → **Upload Files**
- Browse to source file on your PC
- Click Open
- Repeat for each file

**7. Create Symlink for Pattern Data**

In Studio Code Server:
- Click **Terminal** menu → **New Terminal**
- Type these commands:
```bash
cd /config/custom_components/device_atlas
ln -s ../../config data
ls -la
```

You should see: `data -> ../../config`

**8. Restart Home Assistant**
- Go to: **Settings → System → Restart Home Assistant**
- Wait 30-60 seconds for restart

**9. Install the Integration**
- Go to: **Settings → Devices & Services**
- Click **+ ADD INTEGRATION** (bottom right corner)
- Search: **Device Atlas**
- Click to install
- Installation completes (no configuration needed)

**10. Access the Panel**
- Look for **Device Atlas** in left sidebar
- Click it to see your categorized devices!
- (May need to refresh browser if it doesn't appear: Ctrl+Shift+R)

---

## Expected Result

You should see:
- Category cards showing your devices organized by type
- Room filter buttons (if you have areas assigned)
- Click any category → drill into device list
- Unmatched devices section at bottom

**Estimated device counts from your HA instance:**
- display: 3, switch: 5, lighting: 12, mobile: 3, hub: 3
- printer: 3, router: 1, doorbell: 2, climate: 1, lock: 1, vacuum: 1

---

## Troubleshooting

**Panel doesn't appear:**
- Clear browser cache: Ctrl+Shift+R
- Check HA logs: Settings → System → Logs
- Look for "Device Atlas panel registered"

**No devices showing:**
- Check Developer Tools → States for `sensor.device_atlas_*`
- Verify symlink: `ls -la /config/custom_components/device_atlas/data`

Ready to deploy! 🚀
