# Home Assistant Device Database - Research Summary

## Current Status (March 2026)

### What's Available NOW:
✅ **Device Analytics** - Labs feature in HA 2026.2+ (opt-in data collection)
✅ **2,000+ unique devices** across 160+ integrations already collected
✅ **Public dashboard** mentioned with "aggregated statistics and data downloads"
✅ **GitHub repo** - https://github.com/home-assistant/devices (manual submission process)

### What's COMING (First Half 2026):
🔜 **Public web interface** for browsing device database
🔜 **Search functionality** to find devices and compatibility info
🔜 **Download API** for bulk data access
🔜 **Real-world reliability data** (local control, protocols, user ratings)

## Key Findings:

### 1. The Database Initiative
- Launched February 2, 2026 as "Open Home Foundation Device Database"
- Opt-in via Settings > System > Labs > Device Analytics
- Completely anonymized - no personal data collected
- Community-powered from real Home Assistant installations

### 2. What They're Collecting:
Per device:
- Manufacturer, model, model_id
- Supported protocols (Zigbee, Z-Wave, WiFi, Matter, Thread, Bluetooth)
- Local vs cloud connectivity
- Integration used
- Capabilities (sensors, controls, etc.)
- Reliability metrics (from real-world usage)

### 3. Current Data Access:
**Limited** - The blog mentions "public dashboard for aggregated statistics and data downloads"
but the full API/bulk download isn't live yet.

**GitHub Manual Process:**
- https://github.com/home-assistant/devices
- Template for submitting device data
- CSV processing workflow
- Published at https://home-assistant.github.io/devices/

## Comparison: HA Device DB vs Your Atlas

| Feature | HA Device Database | Your HA Device Atlas |
|---------|-------------------|---------------------|
| **Launch** | Feb 2026 (early phase) | March 2026 (you're building now) |
| **Data Source** | Automated from 595k+ HA installations | Community contributions + your HA instance |
| **Scope** | Exhaustive (millions of devices eventually) | Focused (practical device patterns) |
| **Purpose** | "Will this device work?" | "How do I categorize this device?" |
| **Access** | Web interface (coming soon) | JSON files + matcher script |
| **Community** | Opt-in telemetry | Direct GitHub contributions |
| **Speed** | Slow (collecting data now) | Fast (you can add devices today) |

## RECOMMENDATION: Complementary Approach

### Why Your Atlas is Still Valuable:

1. **Different Purpose**
   - HA DB: Device compatibility and reliability
   - Your Atlas: Device categorization and pattern matching
   
2. **Immediate Availability**
   - HA DB: Data collection phase, web UI coming Q2 2026
   - Your Atlas: Working NOW for 29 devices, expandable today

3. **Community Control**
   - HA DB: Centralized by HA team
   - Your Atlas: Community-driven JSON files, anyone can PR

4. **Seeding Strategy**
   - When HA's device DB API launches (Q2 2026), you could:
     * Seed your category patterns from their exhaustive list
     * Validate your manufacturer files against their data
     * Create an import script to bootstrap from HA's database

### Perfect Timing:

You're building the categorization layer RIGHT NOW while HA builds the
device database. When their API goes live, you can:

1. Import manufacturer/model data
2. Auto-generate category JSON files
3. Validate your patterns against their 2,000+ devices
4. Keep the community-driven JSON architecture for flexibility

## Next Steps:

**Short Term (Now - Q2 2026):**
- Continue building JSON configuration architecture
- Collect devices from your HA instance and community
- Build matcher with external JSON patterns

**Mid Term (Q2 2026 - when HA DB launches):**
- Monitor HA's device database API release
- Create import script to seed from their data
- Validate/enhance your category patterns

**Long Term:**
- Your atlas becomes the "smart categorization layer"
- HA's database provides the exhaustive device list
- Together = comprehensive solution

## URLs to Monitor:

- https://analytics.home-assistant.io/ (current analytics)
- https://github.com/home-assistant/devices (manual submission)
- https://www.home-assistant.io/blog/ (watch for device DB launch announcement)
- Discord #device-database channel

## Bottom Line:

YES - HA has exhaustive device data coming, but it's in early collection phase.
Your JSON-based category matching system is complementary and can leverage
their data when it's available. Perfect timing to build in parallel!
