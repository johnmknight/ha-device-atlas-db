/**
 * Device Atlas Panel - Visual categorized device browser
 * Shows devices organized by category with Category × Room filtering
 */

class DeviceAtlasPanel extends HTMLElement {
  constructor() {
    super();
    this.hass = null;
    this._selectedCategory = null;
    this._selectedArea = null;
    this._devices = [];
    this._categories = [];
  }

  set hass(hass) {
    this._hass = hass;
    if (!this.content) {
      this.innerHTML = this.getHTML();
      this.content = this.querySelector('#device-atlas-content');
      this.attachEventListeners();
    }
    this.updatePanel();
  }

  get hass() {
    return this._hass;
  }

  attachEventListeners() {
    // Category card clicks
    this.addEventListener('click', (e) => {
      const categoryCard = e.target.closest('.category-card');
      if (categoryCard) {
        const category = categoryCard.dataset.category;
        this._selectedCategory = this._selectedCategory === category ? null : category;
        this.updatePanel();
      }

      // Area filter clicks
      const areaFilter = e.target.closest('.area-filter');
      if (areaFilter) {
        const area = areaFilter.dataset.area;
        this._selectedArea = this._selectedArea === area ? null : area;
        this.updatePanel();
      }

      // Clear filters
      if (e.target.closest('.clear-filters')) {
        this._selectedCategory = null;
        this._selectedArea = null;
        this.updatePanel();
      }
    });
  }

  updatePanel() {
    if (!this._hass) return;
    
    // Get category sensor data
    this._categories = this.getCategoryData();
    this._devices = this.getAllDevices();
    
    // Render appropriate view
    if (this._selectedCategory) {
      this.renderDeviceList();
    } else {
      this.renderCategoryOverview();
    }
  }

  getCategoryData() {
    const categories = [];
    Object.keys(this._hass.states).forEach(entityId => {
      if (entityId.startsWith('sensor.device_atlas_') && !entityId.includes('unmatched')) {
        const state = this._hass.states[entityId];
        const category = entityId.replace('sensor.device_atlas_', '');
        categories.push({
          name: category,
          count: parseInt(state.state) || 0,
          devices: state.attributes.devices || [],
          icon: this.getCategoryIcon(category)
        });
      }
    });
    return categories.sort((a, b) => b.count - a.count);
  }

  getAllDevices() {
    const devices = [];
    this._categories.forEach(cat => {
      cat.devices.forEach(device => {
        devices.push({
          ...device,
          category: cat.name
        });
      });
    });
    return devices;
  }

  getCategoryIcon(category) {
    const icons = {
      display: 'mdi:monitor',
      printer: 'mdi:printer',
      hub: 'mdi:hub',
      lighting: 'mdi:lightbulb',
      vacuum: 'mdi:robot-vacuum',
      mobile: 'mdi:cellphone',
      climate: 'mdi:thermostat',
      lock: 'mdi:lock',
      doorbell: 'mdi:doorbell-video',
      router: 'mdi:router-wireless',
      switch: 'mdi:light-switch'
    };
    return icons[category] || 'mdi:devices';
  }

  renderCategoryOverview() {
    const filteredCategories = this._selectedArea
      ? this._categories.map(cat => ({
          ...cat,
          devices: cat.devices.filter(d => d.area_id === this._selectedArea),
          count: cat.devices.filter(d => d.area_id === this._selectedArea).length
        })).filter(cat => cat.count > 0)
      : this._categories;

    this.content.innerHTML = `
      <div class="panel-header">
        <h1>Device Atlas</h1>
        <p class="subtitle">Organize your smart home by device type</p>
      </div>

      ${this.renderFilters()}
      
      <div class="category-grid">
        ${filteredCategories.map(cat => this.renderCategoryCard(cat)).join('')}
      </div>

      ${this.renderUnmatched()}
    `;
  }

  renderFilters() {
    const areas = this.getAreas();
    if (areas.length === 0) return '';

    return `
      <div class="filters">
        <div class="filter-label">Filter by Room:</div>
        <div class="area-filters">
          ${areas.map(area => `
            <button class="area-filter ${this._selectedArea === area.id ? 'active' : ''}" 
                    data-area="${area.id}">
              ${area.name}
            </button>
          `).join('')}
          ${this._selectedArea ? '<button class="clear-filters">Clear</button>' : ''}
        </div>
      </div>
    `;
  }

  getAreas() {
    const areaIds = new Set();
    this._devices.forEach(device => {
      if (device.area_id) areaIds.add(device.area_id);
    });
    
    return Array.from(areaIds)
      .map(id => ({
        id,
        name: this._hass.areas?.[id]?.name || id
      }))
      .sort((a, b) => a.name.localeCompare(b.name));
  }

  renderCategoryCard(category) {
    return `
      <div class="category-card" data-category="${category.name}">
        <ha-icon icon="${category.icon}"></ha-icon>
        <div class="category-name">${category.name}</div>
        <div class="category-count">${category.count} devices</div>
      </div>
    `;
  }

  renderDeviceList() {
    const category = this._categories.find(c => c.name === this._selectedCategory);
    if (!category) return;

    const devices = this._selectedArea
      ? category.devices.filter(d => d.area_id === this._selectedArea)
      : category.devices;

    this.content.innerHTML = `
      <div class="panel-header">
        <button class="back-button" onclick="this.getRootNode().host._selectedCategory = null; this.getRootNode().host.updatePanel();">
          ← Back
        </button>
        <h1>${this._selectedCategory} (${devices.length})</h1>
      </div>

      ${this.renderFilters()}

      <div class="device-list">
        ${devices.map(device => this.renderDeviceCard(device)).join('')}
      </div>
    `;
  }

  renderDeviceCard(device) {
    const areaName = device.area_id ? (this._hass.areas?.[device.area_id]?.name || device.area_id) : 'No area';
    
    return `
      <div class="device-card">
        <div class="device-name">${device.name}</div>
        <div class="device-details">
          <span class="manufacturer">${device.manufacturer || 'Unknown'}</span>
          <span class="model">${device.model || 'Unknown'}</span>
        </div>
        <div class="device-area">${areaName}</div>
      </div>
    `;
  }

  renderUnmatched() {
    const unmatchedSensor = this._hass.states['sensor.device_atlas_unmatched'];
    if (!unmatchedSensor || parseInt(unmatchedSensor.state) === 0) return '';

    const unmatchedDevices = unmatchedSensor.attributes.devices || [];

    return `
      <div class="unmatched-section">
        <h2>Unmatched Devices (${unmatchedDevices.length})</h2>
        <p>These devices need patterns added</p>
        <div class="device-list">
          ${unmatchedDevices.slice(0, 5).map(device => this.renderDeviceCard(device)).join('')}
        </div>
        ${unmatchedDevices.length > 5 ? `<p class="more-devices">+ ${unmatchedDevices.length - 5} more</p>` : ''}
      </div>
    `;
  }

  getHTML() {
    return `
      <style>
        :host {
          display: block;
          padding: 20px;
          background: var(--primary-background-color);
        }

        .panel-header {
          margin-bottom: 24px;
        }

        .panel-header h1 {
          margin: 0;
          font-size: 32px;
          font-weight: 300;
          color: var(--primary-text-color);
        }

        .subtitle {
          margin: 8px 0 0 0;
          color: var(--secondary-text-color);
          font-size: 16px;
        }

        .filters {
          margin-bottom: 24px;
          padding: 16px;
          background: var(--card-background-color);
          border-radius: 8px;
        }

        .filter-label {
          font-weight: 500;
          margin-bottom: 12px;
          color: var(--primary-text-color);
        }

        .area-filters {
          display: flex;
          gap: 8px;
          flex-wrap: wrap;
        }

        .area-filter, .clear-filters {
          padding: 8px 16px;
          border: 1px solid var(--divider-color);
          border-radius: 16px;
          background: var(--primary-background-color);
          color: var(--primary-text-color);
          cursor: pointer;
          transition: all 0.2s;
        }

        .area-filter:hover, .clear-filters:hover {
          background: var(--secondary-background-color);
        }

        .area-filter.active {
          background: var(--primary-color);
          color: white;
          border-color: var(--primary-color);
        }

        .clear-filters {
          background: var(--error-color);
          color: white;
          border-color: var(--error-color);
        }

        .category-grid {
          display: grid;
          grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
          gap: 16px;
          margin-bottom: 32px;
        }

        .category-card {
          padding: 24px;
          background: var(--card-background-color);
          border-radius: 8px;
          cursor: pointer;
          transition: transform 0.2s, box-shadow 0.2s;
          text-align: center;
        }

        .category-card:hover {
          transform: translateY(-4px);
          box-shadow: 0 4px 12px rgba(0,0,0,0.1);
        }

        .category-card ha-icon {
          --mdc-icon-size: 48px;
          color: var(--primary-color);
          margin-bottom: 12px;
        }

        .category-name {
          font-size: 18px;
          font-weight: 500;
          color: var(--primary-text-color);
          margin-bottom: 8px;
          text-transform: capitalize;
        }

        .category-count {
          font-size: 14px;
          color: var(--secondary-text-color);
        }

        .device-list {
          display: grid;
          gap: 12px;
        }

        .device-card {
          padding: 16px;
          background: var(--card-background-color);
          border-radius: 8px;
          border-left: 4px solid var(--primary-color);
        }

        .device-name {
          font-size: 16px;
          font-weight: 500;
          color: var(--primary-text-color);
          margin-bottom: 8px;
        }

        .device-details {
          font-size: 14px;
          color: var(--secondary-text-color);
          margin-bottom: 4px;
        }

        .device-details .manufacturer {
          margin-right: 8px;
        }

        .device-area {
          font-size: 12px;
          color: var(--secondary-text-color);
          font-style: italic;
        }

        .unmatched-section {
          margin-top: 32px;
          padding: 24px;
          background: var(--card-background-color);
          border-radius: 8px;
          border-left: 4px solid var(--warning-color);
        }

        .unmatched-section h2 {
          margin: 0 0 8px 0;
          font-size: 20px;
          font-weight: 500;
          color: var(--primary-text-color);
        }

        .unmatched-section p {
          margin: 0 0 16px 0;
          color: var(--secondary-text-color);
        }

        .more-devices {
          text-align: center;
          color: var(--secondary-text-color);
          font-style: italic;
        }

        .back-button {
          padding: 8px 16px;
          margin-bottom: 16px;
          background: var(--primary-color);
          color: white;
          border: none;
          border-radius: 4px;
          cursor: pointer;
          font-size: 14px;
        }

        .back-button:hover {
          opacity: 0.9;
        }
      </style>

      <div id="device-atlas-content"></div>
    `;
  }
}

customElements.define('device-atlas-panel', DeviceAtlasPanel);
