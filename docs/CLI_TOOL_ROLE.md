# ROLE OF CLI TOOL - Development/Testing Only

## What the CLI Tool Is

**NOT an end-user product!**

The CLI tool (`scripts/matcher.py`) is a **development and testing tool** for:

1. **Pattern contributors** - Test patterns locally before submitting PRs
2. **Integration developers** - Validate pattern logic
3. **Maintainers** - Debug pattern issues

## CLI Tool Use Cases

### Use Case 1: Test Pattern Before Submitting PR
```bash
# Contributor wants to add HP printer patterns
# Tests locally first:
python scripts/matcher.py --test-pattern config/categories/printer/hp.json

# Output shows which devices match
# Contributor verifies, then submits PR
```

### Use Case 2: Validate Pattern JSON
```bash
# Check all patterns for syntax errors
python scripts/matcher.py --validate-all

# Reports any JSON syntax errors or schema violations
```

### Use Case 3: Debug Why Device Not Matching
```bash
# Test specific device against all patterns
python scripts/matcher.py --debug-device "HP OfficeJet Pro 9015"

# Shows pattern matching logic step-by-step
```

---

## Who Uses the CLI Tool

**Pattern Contributors:**
- Developers who want to add device support
- Test patterns before submitting to GitHub
- Don't need full HA integration to develop

**Integration Developers:**
- Validate pattern matching logic
- Test changes to matcher algorithm
- CI/CD testing

**NOT End Users:**
- End users install HA integration
- Never touch CLI tool
- Never need Python/git
---

## Repository Structure

```
ha-device-atlas/
├── README.md              # For end users (how to install integration)
├── CONTRIBUTING.md        # For pattern contributors (how to add patterns)
│
├── config/                # Pattern JSON files (THE GOLD!)
│   ├── filters/           # Shared by both CLI tool and integration
│   │   ├── home-assistant.json
│   │   ├── software.json
│   │   └── ...
│   └── categories/
│       ├── display/
│       ├── printer/
│       └── ...
│
├── scripts/               # Development/testing tools
│   └── matcher.py         # For pattern contributors to test locally
│
├── tests/                 # Pattern validation tests
│
└── custom_components/     # Home Assistant integration
    └── device_atlas/
        ├── __init__.py
        ├── manifest.json
        ├── sensor.py
        ├── panel.py
        └── data/          # Symlink to ../../config/
```

**Key Points:**
- Pattern JSON files live in `config/`
- CLI tool (`scripts/matcher.py`) reads from `config/` for testing
- HA integration bundles `config/` as `data/`
- Same patterns, two delivery mechanisms!

---

## Documentation Structure

**README.md** - End user documentation
- How to install via HACS
- What the integration does
- How to use the panel
- How to add private patterns
- How to share patterns (optional)

**CONTRIBUTING.md** - Pattern contributor documentation
- How to add new patterns
- How to test patterns using CLI tool
- Pattern file structure
- Submission guidelines