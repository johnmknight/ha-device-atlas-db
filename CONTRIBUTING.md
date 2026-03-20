# Contributing to HA Device Atlas

Thank you for helping improve device categorization for the Home Assistant community!

## Quick Start

The Device Atlas uses **external JSON files** for all patterns. This means:
- ✅ **Zero merge conflicts** - each manufacturer owns their own file
- ✅ **No code changes needed** - just edit JSON
- ✅ **Fast reviews** - changes are isolated and easy to verify

## What You Can Contribute

### 1. Add New Patterns to Existing Files
**Who:** Anyone who notices a device isn't being categorized correctly

**Example:** You have an HP OfficeJet that isn't being detected as a printer.

**Steps:**
1. Find the file: `config/categories/printer/hp.json`
2. Add your pattern to the `patterns` array:
```json
{
  "category": "printer",
  "manufacturer": "HP",
  "priority": 50,
  "version": "1.1",
  "maintainer": "hp-support",
  "patterns": ["laserjet", "officejet", "deskjet", "envy"],
  "examples": ["HP LaserJet M14-M17", "HP OfficeJet Pro 9015", "HP ENVY 6055e"]
}
```
3. Bump the `version` number (1.0 → 1.1)
4. Add an example to `examples` array (optional but helpful)
5. Test locally (see Testing section below)
6. Submit a pull request with 1 file changed

**That's it!** No merge conflicts with other contributors.

### 2. Create a New Manufacturer File
**Who:** First person adding a device from a new manufacturer

**Example:** You're the first person adding a Canon printer.

**Steps:**
1. Copy an existing file as a template:
```bash
cp config/categories/printer/hp.json config/categories/printer/canon.json
```

2. Edit `config/categories/printer/canon.json`:
```json
{
  "category": "printer",
  "manufacturer": "Canon",
  "priority": 50,
  "version": "1.0",
  "maintainer": "your-github-username",
  "patterns": ["pixma", "maxify", "imageclass"],
  "examples": ["Canon PIXMA TR8620", "Canon MAXIFY GX7021"]
}
```

3. Test locally (see Testing section)
4. Submit PR with 1 new file

**Zero conflict guarantee:** HP and Canon contributors can work simultaneously!

### 3. Add Filter Patterns (Non-Device Detection)
**Who:** Anyone who finds system components being categorized as devices

**Example:** A new HA integration is showing up as a "device"

**Steps:**
1. Find the appropriate filter file in `config/filters/`:
   - `home-assistant.json` - HA core components
   - `software.json` - Apps, plugins, add-ons
   - `services.json` - Servers, brokers, services
   - `virtual-entities.json` - Abstract entities (sun, weather)
   - `network-adapters.json` - Bluetooth/WiFi adapters

2. Add your pattern:
```json
{
  "name": "software",
  "version": "1.1",
  "description": "Apps, plugins, add-ons, and software components",
  "maintainer": "jknight",
  "date": "2026-03-20",
  "patterns": [
    "official apps",
    "home assistant app",
    "hacs",
    "bubble card",
    "your-new-pattern-here"
  ]
}
```

3. Bump version, submit PR

## Testing Your Changes

**Local testing is required before submitting a PR.**

### Prerequisites
- Python 3.8+
- PyYAML, requests libraries

### Test Against Your HA Instance

```bash
# Install dependencies
pip install pyyaml requests

# Run matcher against your Home Assistant
python scripts/matcher.py \
  --ha-url http://YOUR_HA_IP:8123 \
  --token YOUR_LONG_LIVED_ACCESS_TOKEN \
  --output matches.json

# Check the output
cat matches.json
```

**What to look for:**
- Did your new pattern match the device?
- Did it assign the correct category?
- Did it NOT match unintended devices?

### Test Without HA Instance

If you don't have HA running, create a test device file:

```json
[
  {
    "name": "HP OfficeJet Pro 9015",
    "manufacturer": "HP",
    "model": "OfficeJet Pro 9015"
  }
]
```

## JSON File Format Reference

### Category File Format

**Location:** `config/categories/{category}/{manufacturer}.json`

```json
{
  "category": "printer",           // Required: Category name
  "manufacturer": "HP",             // Required: Manufacturer name
  "priority": 50,                   // Required: Pattern priority (see below)
  "version": "1.0",                 // Required: File version (bump on changes)
  "maintainer": "github-username",  // Required: Who maintains this file
  "patterns": [                     // Required: Lowercase search patterns
    "laserjet",
    "officejet"
  ],
  "examples": [                     // Optional: Example device names
    "HP LaserJet M14-M17"
  ]
}
```

**Priority Levels:**
- `110` - Highly specific patterns (exact model numbers)
- `100` - Category-specific patterns (product lines)
- `50` - Standard patterns (general keywords) ← **Use this for most files**
- `40` - Generic fallbacks (manufacturer-only matches)

### Filter File Format

**Location:** `config/filters/{filter-name}.json`

```json
{
  "name": "home-assistant",         // Required: Filter name
  "version": "1.0",                 // Required: File version
  "description": "HA components",   // Required: What this filters
  "maintainer": "github-username",  // Required: Maintainer
  "date": "2026-03-20",            // Required: Last update
  "patterns": [                     // Required: Lowercase patterns
    "home assistant core",
    "home assistant supervisor"
  ]
}
```

## Best Practices

### Pattern Writing Tips

**✅ DO:**
- Use lowercase patterns only
- Use partial strings that are unique to the device
- Include common abbreviations and variations
- Test against real device names from HA

**❌ DON'T:**
- Use overly generic patterns ("smart", "pro", "lite")
- Include uppercase letters (matching is case-insensitive)
- Add punctuation unless necessary
- Create patterns that match multiple device types

**Examples:**

Good patterns:
```json
"patterns": ["laserjet", "officejet", "deskjet"]  // Specific to HP printers
```

Bad patterns:
```json
"patterns": ["hp", "printer"]  // Too generic, could match anything HP
```

### File Organization

- **One manufacturer per file** - `hp.json`, `canon.json`, `brother.json`
- **Generic patterns in generic.json** - Fallback patterns that work for any manufacturer
- **Keep files small** - Split large manufacturers by product line if needed

### Commit Messages

Use clear, descriptive commit messages:
- ✅ "Add Canon PIXMA patterns to printer category"
- ✅ "Fix HP LaserJet detection in printer/hp.json"
- ❌ "Update file"
- ❌ "Changes"

## Pull Request Checklist

Before submitting your PR, verify:

- [ ] Pattern is lowercase
- [ ] File version number bumped
- [ ] Tested locally with matcher.py
- [ ] Pattern matches intended devices only
- [ ] Examples array includes real device names (optional but helpful)
- [ ] No merge conflicts (should be impossible with per-manufacturer files!)
- [ ] Commit message is descriptive

## Need Help?

- **Questions?** Open a GitHub issue with the `question` label
- **Found a bug?** Open an issue with the `bug` label
- **Feature idea?** Open an issue with the `enhancement` label

## Future: HA Device Database Integration

The Home Assistant team is building an official device database (launching Q2 2026).
When their API becomes available, we'll use it to:
- Seed category files with exhaustive device lists
- Validate our patterns against real-world data
- Bootstrap new manufacturer files automatically

Your contributions today build the foundation for that integration!

## Thank You! 🎉

Every pattern you add helps the entire Home Assistant community categorize their devices better.
