# Contributing to the Device Atlas

Thank you for helping expand the Home Assistant Device Atlas! This guide covers everything you need to know.

## Quick Contribution via GitHub Issue

The easiest way to contribute a device:

1. Click **[Add Device](https://github.com/johnmknight/ha-device-atlas-db/issues/new?template=add-device.md)**
2. Fill in the form with device details
3. Submit — we'll create the YAML entry

## Contributing via Pull Request

### Step 1: Fork & Clone

```bash
git clone https://github.com/YOUR_USERNAME/ha-device-atlas-db.git
cd ha-device-atlas-db
```

### Step 2: Create Device Entry

```bash
cp devices/_template.yaml devices/manufacturer_model.yaml
```

Edit the new file with your device's details. Required fields:
- `id` (slug format: lowercase, underscores)
- `manufacturer`
- `model`
- `category`
- `capabilities`
- `last_updated` (today's date)

### Step 3: Validate

```bash
python scripts/validate.py devices/manufacturer_model.yaml
```

### Step 4: Submit PR

```bash
git checkout -b add-device-manufacturer-model
git add devices/manufacturer_model.yaml
git commit -m "Add [Manufacturer] [Model]"
git push origin add-device-manufacturer-model
```

Then open a PR on GitHub.

## Device Naming Conventions

**ID Format:** `manufacturer_model`
- All lowercase
- Underscores instead of spaces/dashes
- No special characters
- Examples: `philips_hue_a19_color`, `aeotec_multisensor6`

**File Format:** Always `.yaml` (not `.yml`)

## What Information to Include

### Minimum Required
- Manufacturer, model, category, capabilities
- At least one protocol
- Product name (if different from model)

### Highly Recommended
- Physical attributes (form factor, dimensions, IP rating)
- Power source and energy specs
- HA integrations that support it
- Product page URL

### Optional but Valuable
- Lifecycle dates (announced, released, EOL)
- Known firmware issues
- Certifications
- Setup quirks or tips

## Quality Guidelines

✅ **Do:**
- Use official manufacturer names
- Include actual model numbers (not SKUs)
- List all supported protocols
- Note any important quirks or limitations
- Add your GitHub username to `contributed_by`

❌ **Don't:**
- Guess at specifications
- Include promotional language
- Add devices you haven't verified exist
- Duplicate existing entries
