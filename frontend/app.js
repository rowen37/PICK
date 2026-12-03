const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const DEFAULT_MAP_SCALE = 1.25;
const DEFAULT_MAP_TX = 500 * (1 - DEFAULT_MAP_SCALE);
const DEFAULT_MAP_TY = 380 * (1 - DEFAULT_MAP_SCALE);

const state = {
  mode: 'observed', network: 'vinted_go', model: 'parcel', threshold: 400,
  window: 'any time', k: 17, scale: DEFAULT_MAP_SCALE, tx: DEFAULT_MAP_TX, ty: DEFAULT_MAP_TY, playing: false
};
const sampledWindows = ['wed_noon', 'wed_evening', 'sat_noon'];
const modelNetworks = new Set(['kmeans_snapped', 'p_median', 'max_coverage']);
const networkOptions = {
  observed: [
    ['vinted_go', 'Vinted Go · observed network'],
    ['usps', 'USPS · postal baseline'],
    ['usps_vinted', 'USPS + Vinted Go'],
    ['candidate_shops', 'All 68 candidate shops']
  ],
  optimized: [
    ['kmeans_snapped', 'K-means · snapped to shops'],
    ['p_median', 'P-median · shortest walk'],
    ['max_coverage', 'Maximum coverage · threshold objective']
  ]
};
const labels = {
  vinted_go: 'Vinted Go', usps: 'USPS', usps_vinted: 'USPS + Vinted Go',
  candidate_shops: 'Candidate shops', kmeans_snapped: 'K-means',
  p_median: 'P-median', max_coverage: 'Maximum coverage'
};
const shortLabels = { vinted_go: 'Observed', kmeans_snapped: 'K-means', p_median: 'P-median', max_coverage: 'Max coverage' };
const windowLabels = { 'any time': 'no opening-hours filter', wed_noon: 'Wednesday at noon', wed_evening: 'Wednesday at 6 PM', sat_noon: 'Saturday at noon' };
const modelColors = { vinted: '#ea580c', usps: '#2563eb', shop: '#0f766e', locker: '#7c3aed' };

let data, project, blockElements = [], siteById, playTimer;

function scenarioKey(network = state.network, model = state.model, window = state.window, threshold = state.threshold, k = state.k) {
  return `${network}|${model}|${window}|${threshold}|${modelNetworks.has(network) ? k : 0}`;
}
function currentScenario(network = state.network, threshold = state.threshold) {
  return data.scenarios[scenarioKey(network, state.model, state.window, threshold, state.k)];
}
function svgPath(polygons) {
  return polygons.map(polygon => polygon.map(ring => ring.map((point, index) => `${index ? 'L' : 'M'}${project(point).join(',')}`).join(' ') + ' Z').join(' ')).join(' ');
}
function linePath(lines, closed = false) {
  return lines.map(line => line.map((point, index) => `${index ? 'L' : 'M'}${project(point).join(',')}`).join('') + (closed ? 'Z' : '')).join('');
}
function coverageColor(value) {
  if (!value) return '#e8edf0';
  if (value < 25) return '#d7ebe7';
  if (value < 50) return '#9acfc6';
  if (value < 75) return '#4ca99e';
  if (value < 100) return '#16766f';
  return '#075d57';
}
function setRangeFill(input) {
  const progress = (input.value - input.min) / (input.max - input.min) * 100;
  input.style.backgroundImage = `linear-gradient(90deg,var(--color-primary) 0 ${progress}%,var(--color-border) ${progress}%)`;
  input.style.backgroundPosition = 'center';
  input.style.backgroundRepeat = 'no-repeat';
  input.style.backgroundSize = '100% 4px';
}
function setupProjection() {
  const [minX, minY, maxX, maxY] = data.meta.bounds;
  const width = maxX - minX, height = maxY - minY;
  const pad = 36, availableWidth = 1000 - pad * 2, availableHeight = 760 - pad * 2;
  const scale = Math.min(availableWidth / width, availableHeight / height);
  const offsetX = (1000 - width * scale) / 2, offsetY = (760 - height * scale) / 2;
  project = ([x, y]) => [+(offsetX + (x - minX) * scale).toFixed(2), +(760 - offsetY - (y - minY) * scale).toFixed(2)];
}
function createSvg(tag, attrs = {}) {
  const element = document.createElementNS('http://www.w3.org/2000/svg', tag);
  Object.entries(attrs).forEach(([key, value]) => element.setAttribute(key, value));
  return element;
}
function renderBaseMap() {
  const landuseOrder = ['residential', 'industrial', 'transport', 'commercial', 'institutional', 'openSpace', 'water'];
  const landuseLayer = $('#landuseLayer');
  landuseOrder.forEach(category => {
    const geometry = data.basemap.landuse[category] || [];
    if (geometry.length) landuseLayer.appendChild(createSvg('path', { d: linePath(geometry, true), class: `landuse ${category}` }));
  });
  $('#buildingLayer').setAttribute('d', linePath(data.basemap.buildings, true));
  $('#roadPath').setAttribute('d', linePath(data.basemap.roads.path));
  $('#roadLocal').setAttribute('d', linePath(data.basemap.roads.local));
  $('#roadMajor').setAttribute('d', linePath(data.basemap.roads.major));

  const blockLayer = $('#blockLayer');
  data.blocks.forEach((block, index) => {
    const path = createSvg('path', { d: svgPath(block.polygons), class: 'block', 'data-index': index, tabindex: '0', 'aria-label': `Census block ${block.id.slice(-4)}` });
    path.addEventListener('pointerenter', event => showBlockTooltip(event, index));
    path.addEventListener('pointermove', moveTooltip);
    path.addEventListener('pointerleave', hideTooltip);
    path.addEventListener('focus', event => showBlockTooltip(event, index));
    path.addEventListener('blur', hideTooltip);
    blockLayer.appendChild(path);
    blockElements.push(path);
  });
  $('#boundaryLayer').appendChild(createSvg('path', { d: svgPath(data.boundary), class: 'boundary' }));
  const demandLayer = $('#demandLayer');
  data.demand.forEach(([x, y, weight]) => {
    const [cx, cy] = project([x, y]);
    demandLayer.appendChild(createSvg('circle', { cx, cy, r: Math.min(2.3, .55 + Math.sqrt(weight) * .045), class: 'demand-point' }));
  });
  demandLayer.classList.add('layer-hidden');
}
function updateBlocks(scenario) {
  blockElements.forEach((element, index) => {
    const value = scenario.blocks[index] || 0;
    element.style.fill = coverageColor(value);
    element.style.opacity = value ? .9 : .78;
  });
}
function renderSites(scenario) {
  const layer = $('#siteLayer');
  layer.replaceChildren();
  scenario.sites.forEach(id => {
    const site = siteById.get(id);
    if (!site) return;
    const [cx, cy] = project([site.x, site.y]);
    const color = modelNetworks.has(state.network) ? '#ea580c' : (modelColors[site.source] || '#0f766e');
    const group = createSvg('g', {
      class: `site-marker${site.inStudy ? '' : ' outside'}`, transform: `translate(${cx} ${cy})`,
      style: `color:${color}`, tabindex: '0', 'aria-label': site.name || site.shopType || 'Unnamed site'
    });
    group.appendChild(createSvg('circle', { r: 6.2, class: 'halo' }));
    group.appendChild(createSvg('circle', { r: site.inStudy ? 3.6 : 3, class: 'core' }));
    group.addEventListener('pointerenter', event => showSiteTooltip(event, site));
    group.addEventListener('pointermove', moveTooltip);
    group.addEventListener('pointerleave', hideTooltip);
    group.addEventListener('focus', event => showSiteTooltip(event, site));
    group.addEventListener('blur', hideTooltip);
    layer.appendChild(group);
  });
}
function formatNumber(value) { return new Intl.NumberFormat('en-US').format(value); }
function updateMetrics(scenario) {
  const percentage = scenario.coverage * 100;
  $('#coverageMetric').innerHTML = `${percentage.toFixed(1)}<small>%</small>`;
  $('#coverageBar').style.width = `${percentage}%`;
  $('#coveragePopulation').textContent = `${formatNumber(scenario.coveredPopulation)} residents are within walking range.`;
  $('#siteMetric').textContent = scenario.siteCount;
  $('#distanceMetric').textContent = scenario.medianM ?? '—';
  $('#mapTitle').textContent = `Residents within a ${state.threshold} m network walk`;
  $('#mapSubtitle').textContent = `${labels[state.network]} · ${state.model === 'parcel' ? 'residential parcel demand' : 'Census block points'} · ${windowLabels[state.window]}`;
  $('#mapStatus').textContent = `${scenario.siteCount} ${scenario.siteCount === 1 ? 'site' : 'sites'} open`;
  $('#scenarioCode').textContent = `${state.model === 'parcel' ? 'PARCEL' : 'BLOCK'} · ${state.threshold} M`;
  updateComparison();
  updateSensitivity();
}
function comparisonScenario(network, threshold = state.threshold) {
  return data.scenarios[scenarioKey(network, state.model, state.window, threshold, modelNetworks.has(network) ? state.k : 0)];
}
function updateComparison() {
  const networks = ['vinted_go', 'kmeans_snapped', 'p_median', 'max_coverage'];
  const host = $('#comparisonBars');
  host.replaceChildren();
  networks.forEach(network => {
    const scenario = comparisonScenario(network);
    if (!scenario) return;
    const row = document.createElement('div');
    row.className = `bar-row${network === state.network ? ' selected' : ''}`;
    row.innerHTML = `<span>${shortLabels[network]}</span><span class="bar-track"><i style="width:${scenario.coverage * 100}%"></i></span><b>${(scenario.coverage * 100).toFixed(1)}%</b>`;
    host.appendChild(row);
  });
}
function updateSensitivity() {
  const host = $('#sensitivityRows');
  host.replaceChildren();
  [200, 400, 800].forEach(threshold => {
    const scenario = currentScenario(state.network, threshold);
    if (!scenario) return;
    const percentage = scenario.coverage * 100;
    const row = document.createElement('div');
    row.className = 'sensitivity-row';
    row.innerHTML = `<span>${threshold} m</span><span class="sensitivity-track" style="--value:${percentage}%"><i style="width:${percentage}%"></i></span><b>${percentage.toFixed(1)}%</b>`;
    host.appendChild(row);
  });
}
function updateNetworkOptions() {
  const select = $('#networkSelect');
  select.replaceChildren();
  networkOptions[state.mode].forEach(([value, label]) => select.add(new Option(label, value)));
  if (!networkOptions[state.mode].some(([value]) => value === state.network)) {
    state.network = state.mode === 'observed' ? 'vinted_go' : 'p_median';
  }
  select.value = state.network;
  $('#networkNote').textContent = state.mode === 'observed'
    ? 'Evaluate real service layers before testing counterfactual locations.'
    : 'Siting models re-solve on the candidate shops open in the selected window (68 at any time).';
}
function update() {
  const scenario = currentScenario();
  if (!scenario) return;
  updateBlocks(scenario);
  renderSites(scenario);
  updateMetrics(scenario);
  $('#kGroup').hidden = !modelNetworks.has(state.network);
  $('#kOutput').textContent = state.k;
}
function showBlockTooltip(event, index) {
  const block = data.blocks[index], value = currentScenario().blocks[index] || 0;
  const tooltip = $('#tooltip');
  tooltip.innerHTML = `<strong>Census block ${block.id.slice(-4)}</strong><span>${value}% of residents covered</span><br><small>${formatNumber(block.population)} residents · ${formatNumber(block.groupQuarters)} in group quarters</small>`;
  tooltip.hidden = false;
  moveTooltip(event);
}
function showSiteTooltip(event, site) {
  const tooltip = $('#tooltip');
  const source = site.source === 'vinted' ? 'Vinted Go' : site.source === 'usps' ? 'USPS' : 'Candidate shop';
  tooltip.innerHTML = `<strong>${site.name || site.shopType || 'Unnamed site'}</strong><span>${source}</span> · ${site.inStudy ? 'inside study area' : 'buffer area'}<br><small>${site.address || 'OpenStreetMap coordinate'}${site.hoursStatus ? ` · hours ${site.hoursStatus}` : ''}</small>`;
  tooltip.hidden = false;
  moveTooltip(event);
}
function moveTooltip(event) {
  const stage = $('.map-stage').getBoundingClientRect(), tooltip = $('#tooltip');
  const x = event.clientX || stage.left + stage.width / 2;
  const y = event.clientY || stage.top + stage.height / 2;
  let left = x - stage.left + 13, top = y - stage.top + 13;
  if (left + 270 > stage.width) left -= 280;
  if (top + 110 > stage.height) top -= 120;
  tooltip.style.left = `${Math.max(8, left)}px`;
  tooltip.style.top = `${Math.max(8, top)}px`;
}
function hideTooltip() { $('#tooltip').hidden = true; }
function applyTransform() { $('#viewport').setAttribute('transform', `translate(${state.tx} ${state.ty}) scale(${state.scale})`); }
function zoom(factor, centerX = 500, centerY = 380) {
  const next = Math.max(1, Math.min(6, state.scale * factor));
  state.tx = centerX - (centerX - state.tx) * (next / state.scale);
  state.ty = centerY - (centerY - state.ty) * (next / state.scale);
  state.scale = next;
  applyTransform();
}
function setupPanZoom() {
  const map = $('#map');
  let drag;
  applyTransform();
  map.addEventListener('wheel', event => {
    event.preventDefault();
    const rect = map.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.18 : .85, (event.clientX - rect.left) / rect.width * 1000, (event.clientY - rect.top) / rect.height * 760);
  }, { passive: false });
  map.addEventListener('pointerdown', event => {
    if (event.target.closest('.site-marker, .block')) return;
    drag = { x: event.clientX, y: event.clientY, tx: state.tx, ty: state.ty };
    map.setPointerCapture(event.pointerId);
    map.classList.add('dragging');
  });
  map.addEventListener('pointermove', event => {
    if (!drag) return;
    const rect = map.getBoundingClientRect();
    state.tx = drag.tx + (event.clientX - drag.x) / rect.width * 1000;
    state.ty = drag.ty + (event.clientY - drag.y) / rect.height * 760;
    applyTransform();
  });
  map.addEventListener('pointerup', () => { drag = null; map.classList.remove('dragging'); });
  $('#zoomIn').addEventListener('click', () => zoom(1.25));
  $('#zoomOut').addEventListener('click', () => zoom(.8));
  $('#zoomReset').addEventListener('click', () => {
    state.scale = DEFAULT_MAP_SCALE;
    state.tx = DEFAULT_MAP_TX;
    state.ty = DEFAULT_MAP_TY;
    applyTransform();
  });
}
function setActiveButton(groupSelector, value) {
  $$(groupSelector).forEach(button => {
    const active = button.dataset.value === value;
    button.classList.toggle('active', active);
    button.setAttribute('aria-pressed', String(active));
  });
}
function setupControls() {
  $$('#analysisMode button').forEach(button => button.addEventListener('click', () => {
    state.mode = button.dataset.value;
    setActiveButton('#analysisMode button', state.mode);
    updateNetworkOptions();
    update();
  }));
  $('#networkSelect').addEventListener('change', event => { state.network = event.target.value; update(); });
  $('#windowSelect').addEventListener('change', event => { state.window = event.target.value; update(); });
  $$('#modelControl button').forEach(button => button.addEventListener('click', () => {
    state.model = button.dataset.value;
    setActiveButton('#modelControl button', state.model);
    update();
  }));
  $$('#thresholdControl button').forEach(button => button.addEventListener('click', () => {
    state.threshold = Number(button.dataset.value);
    setActiveButton('#thresholdControl button', String(state.threshold));
    update();
  }));
  $('#kRange').addEventListener('input', event => { state.k = Number(event.target.value); setRangeFill(event.target); update(); });
  setupLayerControl();
  $('#playButton').addEventListener('click', togglePlayback);
  setRangeFill($('#kRange'));
}
function setLayerVisibility(layer, visible) {
  const targets = {
    coverage: ['#blockLayer'], sites: ['#siteLayer'], demand: ['#demandLayer'], boundary: ['#boundaryLayer'],
    roads: ['#roadPath', '#roadLocal', '#roadMajor'], buildings: ['#buildingLayer'], landuse: ['#landuseLayer']
  }[layer] || [];
  targets.forEach(selector => $(selector)?.classList.toggle('layer-hidden', !visible));
  if (layer === 'coverage') $('#map').classList.toggle('coverage-off', !visible);
}
function setupLayerControl() {
  const button = $('#layerMenuButton'), panel = $('#layerPanel');
  const close = () => { panel.hidden = true; button.setAttribute('aria-expanded', 'false'); };
  button.addEventListener('click', () => {
    const open = button.getAttribute('aria-expanded') === 'true';
    panel.hidden = open;
    button.setAttribute('aria-expanded', String(!open));
  });
  $('#layerPanelClose').addEventListener('click', () => { close(); button.focus(); });
  $$('.layer-row input').forEach(input => {
    setLayerVisibility(input.dataset.layer, input.checked);
    input.addEventListener('change', () => setLayerVisibility(input.dataset.layer, input.checked));
  });
  document.addEventListener('pointerdown', event => {
    if (!event.target.closest('.map-toolbar')) close();
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !panel.hidden) { close(); button.focus(); }
  });
}
function togglePlayback() {
  state.playing = !state.playing;
  const button = $('#playButton');
  button.classList.toggle('playing', state.playing);
  button.setAttribute('aria-pressed', String(state.playing));
  button.querySelector('.play-icon path').setAttribute('d', state.playing ? 'M6 5h3v10H6zM11 5h3v10h-3z' : 'M7 5.5v9l7-4.5-7-4.5Z');
  button.querySelector('.button-label').textContent = state.playing ? 'Stop cycling sampled times' : 'Cycle through 3 study snapshots';
  clearInterval(playTimer);
  if (state.playing) {
    if (!sampledWindows.includes(state.window)) {
      state.window = sampledWindows[0];
      $('#windowSelect').value = state.window;
      update();
    }
    playTimer = setInterval(() => {
      state.window = sampledWindows[(sampledWindows.indexOf(state.window) + 1) % sampledWindows.length];
      $('#windowSelect').value = state.window;
      update();
    }, 1900);
  }
}
function setupCoordinateReadout() {
  $('#map').addEventListener('pointermove', event => {
    if (event.buttons) return;
    const rect = $('#map').getBoundingClientRect();
    const px = (event.clientX - rect.left) / rect.width, py = (event.clientY - rect.top) / rect.height;
    const lon = -75.2331 + px * .063, lat = 39.9718 - py * .0387;
    $('#coordinateReadout').textContent = `${lat.toFixed(3)}° N · ${Math.abs(lon).toFixed(3)}° W`;
  });
}
async function init() {
  try {
    const response = await fetch('data/map-data.json?v=4');
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    data = await response.json();
    siteById = new Map(data.sites.map(site => [site.id, site]));
    setupProjection();
    renderBaseMap();
    updateNetworkOptions();
    setupPanZoom();
    setupControls();
    setupCoordinateReadout();
    update();
  } catch (error) {
    $('.map-stage').innerHTML = `<div style="padding:80px 28px;color:#9a3412"><h2>Map data could not be loaded</h2><p>Run <code>python3 frontend/build_map_data.py</code>, then open this page through a local HTTP server.</p><small>${error.message}</small></div>`;
  }
}
init();
