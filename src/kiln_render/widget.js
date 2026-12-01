// Kiln is loaded from npm through a CDN; bump the version here to update it
const KILN_URL = 'https://cdn.jsdelivr.net/npm/kiln-render@0.6.1/lib/kiln-render.js';

// Camera changes reach Python this long after the camera stops moving
const CAMERA_SYNC_MS = 250;

let kiln = null;
const loadKiln = () => (kiln ??= import(KILN_URL));

function sameCamera(a, b) {
  return a.length === b.length && a.every((v, i) => Math.abs(v - b[i]) < 1e-4);
}

function render({ model, el }) {
  const canvas = document.createElement('canvas');
  canvas.style.cssText = 'display:block;width:100%;touch-action:none';
  const status = document.createElement('div');
  status.style.cssText = 'font:12px sans-serif;opacity:0.7;padding-top:4px';
  el.append(canvas, status);

  let viewer = null;
  let generation = 0;
  let cameraTimer = 0;

  const setHeight = () => { canvas.style.height = `${model.get('height')}px`; };

  const report = (text) => {
    status.textContent = text;
    model.set('status', text);
    model.save_changes();
  };

  const close = () => {
    clearTimeout(cameraTimer);
    viewer?.dispose();
    viewer = null;
  };

  const open = async () => {
    close();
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
    if (model.get('window_center') !== null) options.windowCenter = model.get('window_center');
    if (model.get('window_width') !== null) options.windowWidth = model.get('window_width');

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
  };

  setHeight();
  model.on('change:height', setHeight);
  model.on('change:url', open);
  model.on('change:mode', () => { if (viewer) viewer.mode = model.get('mode'); });
  model.on('change:colormap', () => {
    if (!viewer) return;
    viewer.transferFunction.setPreset(model.get('colormap'));
    viewer.renderer.resetAccumulation();
  });
  model.on('change:up', () => viewer?.camera.setUpAxis(model.get('up')));
  model.on('change:window_center', () => {
    if (viewer && model.get('window_center') !== null) viewer.windowCenter = model.get('window_center');
  });
  model.on('change:window_width', () => {
    if (viewer && model.get('window_width') !== null) viewer.windowWidth = model.get('window_width');
  });
  model.on('change:camera', () => {
    const camera = model.get('camera');
    if (viewer && camera.length === 6 && !sameCamera(camera, viewer.camera.getOrbitState())) {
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
