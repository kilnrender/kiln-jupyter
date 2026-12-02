// Kiln is loaded from npm through a CDN; bump the version here to update it
const KILN_URL = 'https://cdn.jsdelivr.net/npm/kiln-render@0.6.1/lib/kiln-render.js';

// Camera changes reach Python this long after the camera stops moving
const CAMERA_SYNC_MS = 250;

// The line under the view shows how much has been streamed, refreshed this often
const STATS_MS = 500;

let kiln = null;
const loadKiln = () => (kiln ??= import(KILN_URL));

// Auto contrast, as in Kiln's viewers: window over the 0.5–99.5th percentile of the coarsest level
const AUTO_CONTRAST_BINS = 4096;

function percentileWindow(histogram, lo = 0.005, hi = 0.995) {
  const bins = histogram.length;
  // Bin 0 is skipped so zero padding and empty background don't drag the lower bound down
  let total = 0;
  for (let i = 1; i < bins; i++) total += histogram[i];
  if (total === 0) return null;
  let loBin = -1;
  let hiBin = bins - 1;
  let count = 0;
  for (let i = 1; i < bins; i++) {
    count += histogram[i];
    if (loBin < 0 && count >= total * lo) loBin = i;
    if (count >= total * hi) { hiBin = i; break; }
  }
  const min = loBin / (bins - 1);
  const max = Math.min(1, (hiBin + 1) / (bins - 1));
  const width = Math.max(0.001, max - min);
  return { center: min + width / 2, width };
}

const SIZE_UNITS = ['B', 'kB', 'MB', 'GB', 'TB'];

function formatBytes(bytes) {
  let unit = 0;
  while (bytes >= 1000 && unit < SIZE_UNITS.length - 1) {
    bytes /= 1000;
    unit++;
  }
  return `${unit > 0 && bytes < 10 ? bytes.toFixed(1) : Math.round(bytes)} ${SIZE_UNITS[unit]}`;
}

const DTYPE_BYTES = { uint8: 1, int8: 1, uint16: 2, int16: 2, float32: 4, float64: 8 };

// Uncompressed size of the full-resolution data: every channel and timepoint
function datasetBytes(m) {
  const voxels = m.dimensions[0] * m.dimensions[1] * m.dimensions[2];
  const bytesPerVoxel = DTYPE_BYTES[m.dtype] ?? m.bitDepth / 8;
  return voxels * bytesPerVoxel * (m.sourceChannelCount ?? m.numChannels ?? 1) * (m.timepointCount ?? 1);
}

const round3 = (x) => Math.round(x * 1000) / 1000;
const toHex = (rgb) => `#${rgb.map((v) => Math.round(Math.min(1, Math.max(0, v)) * 255).toString(16).padStart(2, '0')).join('')}`;
const fromHex = (hex) => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);

function sameCamera(a, b) {
  return a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < 1e-4);
}

function render({ model, el }) {
  // Right-drag pans the view, so JupyterLab's context menu must stay out of the way
  el.setAttribute('data-jp-suppress-context-menu', '');
  let canvas = null;
  const status = document.createElement('div');
  status.style.cssText = 'font:12px sans-serif;opacity:0.7;padding-top:4px';
  el.append(status);

  let viewer = null;
  let generation = 0;
  let cameraTimer = 0;
  let statsTimer = 0;
  // The camera the dataset opened with; setting camera to [] returns to it
  let homeCamera = null;
  // Loading state or error; the streaming stats show when there is none
  let statusText = '';
  let statsText = '';
  // Window fields to fit once the coarsest level has loaded
  let autoFields = [];

  const setHeight = () => { canvas.style.height = `${model.get('height')}px`; };

  // Each dataset gets a fresh canvas: a reused one keeps its size, and the new viewer never sizes its targets
  const replaceCanvas = () => {
    const fresh = document.createElement('canvas');
    fresh.style.cssText = 'display:block;width:100%;touch-action:none';
    canvas ? canvas.replaceWith(fresh) : el.prepend(fresh);
    canvas = fresh;
    setHeight();
  };

  const showStatus = () => { status.textContent = statusText || statsText; };

  const report = (text) => {
    statusText = text;
    showStatus();
    model.set('status', text);
    model.save_changes();
  };

  const updateStats = () => {
    if (!viewer) return;
    const s = viewer.streamingManager.getStats();
    const loading = s.pendingCount > 0 ? ` · loading ${s.pendingCount} bricks` : '';
    statsText = `Streamed ${formatBytes(s.totalBytesDownloaded)} of ${formatBytes(datasetBytes(viewer.metadata))}${loading}`;
    showStatus();
  };

  // Fit the pending window fields; false while the coarsest level is still loading
  // Multichannel display state as the `channels` field: one entry per shown channel, none for single-channel data
  const channelState = () => {
    const m = viewer.metadata;
    const r = viewer.renderer;
    if (m.numChannels <= 1) return [];
    return Array.from({ length: m.numChannels }, (_, ch) => ({
      name: m.channels?.[ch]?.label || `Channel ${m.sourceChannels?.[ch] ?? ch}`,
      color: toHex([...r.channelColors.slice(ch * 4, ch * 4 + 3)]),
      visible: r.channelColors[ch * 4 + 3] > 0,
      window_center: round3(r.channelWindowCenter[ch]),
      window_width: round3(r.channelWindowWidth[ch]),
    }));
  };

  const publishChannels = () => {
    if (!viewer) return;
    model.set('channels', channelState());
    model.save_changes();
  };

  // Fit the window to the 0.5–99.5th percentile of the coarsest level: per channel for multichannel data,
  // else the pending window fields. False while the coarsest level is still loading.
  const autoContrast = () => {
    if (!viewer) return false;
    const channels = viewer.metadata.numChannels;
    if (channels > 1) {
      let fitted = false;
      for (let ch = 0; ch < channels; ch++) {
        const w = percentileWindow(viewer.streamingManager.getChannelHistogram(ch, AUTO_CONTRAST_BINS) ?? []);
        if (!w) continue; // hidden channels aren't streamed, so they have no histogram
        viewer.renderer.setChannelWindow(ch, w.center, w.width);
        fitted = true;
      }
      if (!fitted) return false;
      autoFields = [];
      publishChannels();
      return true;
    }
    const histogram = viewer.streamingManager.getChannelHistogram(0, AUTO_CONTRAST_BINS);
    const fitted = histogram && percentileWindow(histogram);
    if (!fitted) return false;
    const values = { window_center: fitted.center, window_width: fitted.width };
    for (const field of autoFields) model.set(field, values[field]);
    model.save_changes();
    autoFields = [];
    return true;
  };

  const close = () => {
    clearTimeout(cameraTimer);
    clearInterval(statsTimer);
    statsText = '';
    viewer?.dispose();
    viewer = null;
  };

  const open = async () => {
    close();
    replaceCanvas();
    const current = ++generation;
    const url = model.get('url');
    if (!url) return report('No dataset URL.');
    if (!navigator.gpu) return report('WebGPU is not available in this browser.');

    const options = {
      mode: model.get('mode'),
      tfPreset: model.get('colormap'),
      upAxis: model.get('up'),
    };
    const camera = model.get('camera');
    if (camera.length === 6) options.cam = camera;
    if (model.get('timepoint') > 0) options.timepoint = model.get('timepoint');
    if (model.get('window_center') !== null) options.windowCenter = model.get('window_center');
    if (model.get('window_width') !== null) options.windowWidth = model.get('window_width');
    // Windows derived while the base level loads (float data) reach Python too
    options.onChannelWindowsChanged = () => publishChannels();

    report('Loading…');
    let created;
    try {
      const { KilnViewer } = await loadKiln();
      created = await KilnViewer.create(canvas, url, options);
    } catch (e) {
      if (current === generation) report(`Could not open ${url}: ${e?.message ?? e}`);
      return;
    }
    if (current !== generation) {
      created.dispose();
      return;
    }
    viewer = created;
    if (!options.cam) homeCamera = [...viewer.camera.getOrbitState()];
    model.set('timepoints', viewer.metadata.timepointCount ?? 1);
    model.set('channels', channelState());
    model.save_changes();
    const missing = ['window_center', 'window_width'].filter((field) => model.get(field) === null);
    autoFields = [...new Set([...autoFields, ...missing])];
    viewer.streamingManager.setBaseLodLoadedCallback(() => { if (autoFields.length) autoContrast(); });
    if (autoFields.length) autoContrast();

    let last = viewer.camera.getOrbitState();
    viewer.onBeforeFrame = () => {
      const now = viewer.camera.getOrbitState();
      if (sameCamera(now, last)) return;
      last = now;
      clearTimeout(cameraTimer);
      cameraTimer = setTimeout(() => {
        model.set('camera', [...last]);
        model.save_changes();
      }, CAMERA_SYNC_MS);
    };
    report('');
    statsTimer = setInterval(updateStats, STATS_MS);
    updateStats();
  };

  model.on('change:height', setHeight);
  model.on('change:url', open);
  model.on('change:mode', () => { if (viewer) viewer.mode = model.get('mode'); });
  model.on('change:colormap', () => {
    if (!viewer) return;
    viewer.transferFunction.setPreset(model.get('colormap'));
    viewer.renderer.resetAccumulation();
  });
  model.on('change:up', () => viewer?.camera.setUpAxis(model.get('up')));
  model.on('change:channels', () => {
    if (!viewer || viewer.metadata.numChannels <= 1) return;
    const r = viewer.renderer;
    model.get('channels').slice(0, viewer.metadata.numChannels).forEach((c, ch) => {
      const [red, green, blue] = fromHex(c.color);
      const current = r.channelColors.slice(ch * 4, ch * 4 + 4);
      const recoloured = [red, green, blue].some((v, i) => Math.abs(v - current[i]) > 0.003);
      if (recoloured || (current[3] > 0) !== c.visible) {
        // Alpha is the channel's weight; keep it while the channel stays visible
        r.setChannelColor(ch, red, green, blue, c.visible ? current[3] || 1 : 0);
      }
      if (Math.abs(c.window_center - r.channelWindowCenter[ch]) > 1e-4 || Math.abs(c.window_width - r.channelWindowWidth[ch]) > 1e-4) {
        r.setChannelWindow(ch, c.window_center, Math.max(0.001, c.window_width));
      }
    });
  });
  model.on('change:timepoint', () => {
    const timepoint = model.get('timepoint');
    if (!viewer || timepoint === (viewer.metadata.timepoint ?? 0)) return;
    try {
      viewer.setSourceSelection({ sourceChannels: viewer.metadata.sourceChannels, timepoint });
    } catch (e) {
      report(`Could not show timepoint ${timepoint}: ${e?.message ?? e}`);
    }
  });
  model.on('change:window_center', () => {
    if (viewer && model.get('window_center') !== null) viewer.windowCenter = model.get('window_center');
  });
  model.on('change:window_width', () => {
    if (viewer && model.get('window_width') !== null) viewer.windowWidth = model.get('window_width');
  });
  model.on('msg:custom', (msg) => {
    if (msg?.type !== 'auto-contrast') return;
    autoFields = ['window_center', 'window_width'];
    autoContrast();
  });
  model.on('msg:custom', async (msg) => {
    if (msg?.type !== 'screenshot') return;
    // Without image bytes the kernel drops the request
    if (!viewer) return model.send({ type: 'screenshot' });
    try {
      const image = await viewer.captureImage();
      model.send({ type: 'screenshot' }, undefined, [await image.arrayBuffer()]);
    } catch {
      model.send({ type: 'screenshot' });
    }
  });
  model.on('change:camera', () => {
    const camera = model.get('camera');
    if (!viewer) return;
    if (camera.length === 0 && homeCamera) {
      viewer.camera.setOrbitState(homeCamera);
    } else if (camera.length === 6 && !sameCamera(camera, viewer.camera.getOrbitState())) {
      viewer.camera.setOrbitState(camera);
    }
  });

  open();
  return () => {
    generation++;
    close();
  };
}

export default { render };
