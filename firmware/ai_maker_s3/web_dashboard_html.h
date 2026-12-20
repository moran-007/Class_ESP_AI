#pragma once

namespace ai_maker {

inline constexpr char kDashboardPage[] = R"HTML(<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width,initial-scale=1">
  <title>ESP32-S3 设备面板</title>
  <style>
    :root{color-scheme:dark;font:16px system-ui,sans-serif;color:#edf5f4;background:#111d24}
    *{box-sizing:border-box}
    body{margin:0}
    main{max-width:1000px;margin:auto;padding:32px 20px 48px}
    header,.actions,.add-widget,.camera-controls{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
    header{justify-content:space-between;margin-bottom:16px}
    h1,h2,p{margin:0}
    h1{font-size:clamp(1.4rem,4vw,2rem);overflow-wrap:anywhere}
    h2{font-size:1.12rem;overflow-wrap:anywhere}
    section{min-width:0}
    .panel{border:1px solid #35515b;background:#192b34;border-radius:12px;padding:18px}
    .editor,.access{margin:0 0 14px}
    .grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,270px),1fr))}
    .camera{grid-column:1/-1}
    dl{display:grid;grid-template-columns:auto minmax(0,1fr);gap:8px 14px;margin:12px 0 0}
    dt,.hint{color:#b1c4c8}
    dd{margin:0;overflow-wrap:anywhere}
    .hint,.feedback{margin-top:10px}
    .feedback:empty{display:none}
    button,input,select{font:inherit;color:inherit}
    button,input,select{border:1px solid #60808a;border-radius:7px;background:#13222b;padding:8px 11px}
    button{min-height:40px;cursor:pointer}
    button.primary{background:#abe4d4;border-color:#abe4d4;color:#122932;font-weight:650}
    button:disabled{opacity:.5;cursor:default}
    :focus-visible{outline:2px solid #b0edda;outline-offset:2px}
    input{min-width:0}
    .field{display:grid;gap:5px;margin-top:12px}
    .field input{width:min(100%,390px)}
    .actions,.add-widget,.camera-controls{margin-top:12px}
    ol{padding-left:1.5rem;margin:12px 0}
    li{padding:4px 0}
    .row{display:flex;align-items:end;gap:7px;flex-wrap:wrap}
    .row label{display:grid;gap:5px;flex:1 1 180px}
    canvas{display:block;width:min(100%,640px);height:auto;aspect-ratio:4/3;background:#0a1218;border-radius:8px;margin-top:12px}
    canvas[data-native]{width:min(100%,320px)}
    canvas[data-native][width="160"]{width:min(100%,160px)}
    .camera-controls a{color:#abe4d4}
    [hidden]{display:none!important}
    @media(max-width:480px){main{padding:20px 12px}.panel{padding:14px}header{align-items:flex-start}}
  </style>
</head>
<body>
<main>
  <header>
    <div><h1 id="page-title">ESP32-S3</h1><p id="connection" class="hint" role="status">正在连接</p></div>
    <button type="button" id="edit" aria-controls="editor" aria-expanded="false" disabled>自定义面板</button>
  </header>

  <section class="panel access" id="access" hidden>
    <label class="field" for="token">网页控制令牌
      <input id="token" type="password" autocomplete="off" spellcheck="false" autocapitalize="none">
    </label>
  </section>

  <section class="panel editor" id="editor" aria-labelledby="editor-title" hidden>
    <h2 id="editor-title">自定义面板</h2>
    <form id="layout-form" autocomplete="off">
      <label class="field" for="layout-title">页面名称
        <input id="layout-title" type="text" maxlength="48" required>
      </label>
      <ol id="editor-widgets"></ol>
      <div class="add-widget" id="add-widget">
        <label for="new-widget">添加模块</label>
        <select id="new-widget"></select>
        <button id="add" type="button">添加</button>
      </div>
      <div class="actions">
        <button id="save" class="primary" type="submit">保存到设备</button>
        <button id="cancel" type="button">取消</button>
      </div>
      <p class="feedback" id="edit-feedback" role="status"></p>
    </form>
  </section>

  <div class="grid" id="widgets"></div>
</main>

<script>
'use strict';

const widgetNames = {status: '设备状态', camera: '相机画面', program: '板端程序'};
const $ = id => document.getElementById(id);
const encoder = new TextEncoder();
let layout = null;
let draft = null;
let state = null;
let cameraView = null;
let previewMode = null;
let previewFps = 0;
let statusView = null;
let programView = null;
let saving = false;
let sendingProgram = false;
let statusTask = null;

function element(tag, label, className) {
  const node = document.createElement(tag);
  if (label) node.textContent = label;
  if (className) node.className = className;
  return node;
}

function button(label, action, className) {
  const node = element('button', label, className);
  node.type = 'button';
  node.addEventListener('click', action);
  return node;
}

function show(node, text) {
  if (node.textContent !== text) node.textContent = text;
}

function copyLayout(value) {
  return {title: value.title, widgets: value.widgets.map(widget => ({...widget}))};
}

function boundedText(value, limit) {
  return typeof value === 'string' && value.trim() !== '' &&
    encoder.encode(value).length <= limit && !/[\x00-\x1f\x7f]/.test(value);
}

function validLayout(value) {
  if (!value || !boundedText(value.title, 48) || !Array.isArray(value.widgets) ||
      value.widgets.length < 1 || value.widgets.length > 3) return false;
  const used = new Set();
  for (const widget of value.widgets) {
    if (!widget || !Object.hasOwn(widgetNames, widget.type) || used.has(widget.type) ||
        !boundedText(widget.label, 32)) return false;
    used.add(widget.type);
  }
  return true;
}

function sameLayout(a, b) {
  return a.title === b.title && a.widgets.length === b.widgets.length &&
    a.widgets.every((widget, index) => widget.type === b.widgets[index].type &&
      widget.label === b.widgets[index].label);
}

async function request(path, options = {}, decode = response => response.json(), timeoutMs = 5000, streaming = false) {
  const controller = new AbortController();
  const signal = options.signal;
  const stop = () => controller.abort();
  if (signal?.aborted) stop();
  else signal?.addEventListener('abort', stop, {once: true});
  let timeout;
  const refreshTimeout = () => {
    clearTimeout(timeout);
    timeout = setTimeout(stop, timeoutMs);
  };
  refreshTimeout();
  try {
    const response = await fetch(path, {
      cache: 'no-store', credentials: 'omit', redirect: 'error', ...options, signal: controller.signal
    });
    if (!response.ok) {
      if (response.status === 401 || response.status === 403) throw Error('令牌无效或设备拒绝写入');
      if (response.status === 503 && (path.startsWith('/stream') || path.startsWith('/frame?'))) {
        const cause = await response.text();
        if (cause === 'CAMERA_QVGA_UNAVAILABLE' || cause === 'CAMERA_FORMAT_UNSUPPORTED' ||
            cause === 'CAMERA_SENSOR_MISMATCH' || cause === 'CAMERA_STREAM_BUSY') {
          const error = Error(cause);
          error.code = cause;
          throw error;
        }
      }
      if (response.status === 503 && path.startsWith('/photo?')) {
        const cause = await response.text();
        if (cause === 'CAMERA_FORMAT_UNSUPPORTED') throw Error('相机不支持原生 JPEG，请选择 PNG');
        if (cause === 'CAMERA_PHOTO_SIZE_UNAVAILABLE' || cause === 'CAMERA_INIT_FAILED' ||
            cause === 'CAMERA_CAPTURE_FAILED')
          throw Error('相机未能拍摄这一档，请切换拍照分辨率');
      }
      if (response.status === 409 || response.status === 503) throw Error('设备暂不可用，请稍后重试');
      throw Error('请求失败（HTTP ' + response.status + '）');
    }
    return await (streaming ? decode(response, refreshTimeout) : decode(response));
  } finally {
    clearTimeout(timeout);
    if (streaming) stop();
    signal?.removeEventListener('abort', stop);
  }
}

async function post(path, data) {
  const token = $('token').value.trim();
  if (!token) {
    $('token').focus();
    throw Error('请输入网页控制令牌');
  }
  return request(path, {
    method: 'POST',
    headers: {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + token},
    body: JSON.stringify(data)
  }, () => undefined);
}

function makeStatus(panel) {
  const list = element('dl');
  statusView = {};
  for (const [key, label] of [['board', '板型'], ['firmware', '固件'], ['ip', '地址']]) {
    const value = element('dd', '—');
    statusView[key] = value;
    list.append(element('dt', label), value);
  }
  panel.append(list);
}

function makeCamera(panel) {
  panel.classList.add('camera');
  const canvas = element('canvas');
  canvas.width = 320;
  canvas.height = 240;
  canvas.hidden = true;
  canvas.dataset.native = '';
  canvas.setAttribute('aria-label', '实时相机画面');
  const caption = element('span', '正在查询设备');
  const feedback = element('p', '', 'feedback');
  feedback.setAttribute('role', 'status');
  const download = element('a', '下载照片');
  download.hidden = true;
  const mode = element('select');
  mode.setAttribute('aria-label', '预览格式与分辨率');
  const jpegSupported = typeof createImageBitmap === 'function';
  const modes = [['320x240', 'RGB565 · 320×240'], ['160x120', 'RGB565 · 160×120']];
  if (jpegSupported) modes.unshift(['jpeg', 'JPEG · 320×240 高帧率']);
  for (const [value, label] of modes) {
    const option = element('option', label);
    option.value = value;
    mode.append(option);
  }
  mode.value = previewMode ?? (jpegSupported && state?.camera_preview_default === 'jpeg' ? 'jpeg' : '320x240');
  const fps = element('select');
  fps.id = 'preview-fps';
  const fpsLabel = element('label', '预览帧率');
  fpsLabel.htmlFor = fps.id;
  for (const rate of [0, 5, 10, 15, 20, 25, 30]) {
    const option = element('option', rate ? rate + ' 帧/秒' : '最高（跟随来帧）');
    option.value = String(rate);
    fps.append(option);
  }
  fps.value = String(previewFps);
  const photoFormat = element('select');
  photoFormat.setAttribute('aria-label', '照片格式');
  const jpegPhoto = state?.camera_jpeg_photo_max === '2048x1536';
  if (jpegPhoto) {
    const option = element('option', 'JPEG 原图');
    option.value = 'jpeg';
    photoFormat.append(option);
  }
  const png = element('option', 'PNG');
  png.value = 'png';
  photoFormat.append(png);
  photoFormat.hidden = !jpegPhoto;
  const photoSize = element('select');
  photoSize.setAttribute('aria-label', '拍照分辨率');
  function updatePhotoSizes() {
    const prior = photoSize.value || '800x600';
    const sizes = ['320x240', '640x480', '800x600', '1024x768', '1600x1200'];
    if (photoFormat.value === 'jpeg') sizes.push('2048x1536');
    photoSize.replaceChildren();
    for (const dimensions of sizes) {
      const pixels = dimensions === '2048x1536' ? '（约 315 万像素）' :
        dimensions === '1600x1200' ? '（192 万像素）' : '';
      const option = element('option', dimensions.replace('x', ' × ') + pixels);
      option.value = dimensions;
      photoSize.append(option);
    }
    photoSize.value = sizes.includes(prior) ? prior : '1600x1200';
  }
  updatePhotoSizes();
  photoFormat.onchange = updatePhotoSizes;
  const view = {canvas, caption, feedback, download, mode, fps, photoSize, photoFormat,
    playing: true, count: 0, since: performance.now(), nextDraw: 0};
  fps.onchange = () => {
    previewFps = Number(fps.value);
    view.nextDraw = 0;
    view.count = 0;
    view.since = performance.now();
  };
  view.toggle = button('暂停', () => {
    view.playing = !view.playing;
    if (!view.playing) view.previewAbort?.abort();
    show(view.toggle, view.playing ? '暂停' : '继续');
    show(caption, view.playing ? '正在接收' : '已暂停');
    view.nextDraw = 0;
    view.count = 0;
    view.since = performance.now();
  });
  const zoom = button('适应窗口', () => {
    const native = view.canvas.toggleAttribute('data-native');
    show(zoom, native ? '适应窗口' : '原尺寸');
  });
  view.shoot = button('拍照', () => takePhoto(view), 'primary');
  mode.onchange = () => {
    previewMode = mode.value;
    view.previewAbort?.abort();
    if (view.playing) show(view.caption, '正在切换预览');
    view.nextDraw = 0;
    view.count = 0;
    view.since = performance.now();
  };
  const controls = element('div', '', 'camera-controls');
  controls.append(caption, mode, fpsLabel, fps, view.toggle, zoom);
  const photoControls = element('div', '', 'camera-controls');
  photoControls.append(element('span', '拍照下载'), photoSize, photoFormat, view.shoot, download);
  panel.append(canvas, controls, photoControls, feedback);
  cameraView = view;
}

function makeProgram(panel) {
  const running = element('p', '正在查询设备', 'hint');
  const result = element('p', '', 'feedback');
  const feedback = element('p', '', 'feedback');
  feedback.setAttribute('role', 'status');
  const start = button('启动已保存程序', () => sendProgram('start'), 'primary');
  const stop = button('停止程序', () => sendProgram('stop'));
  const actions = element('div', '', 'actions');
  actions.append(start, stop);
  panel.append(running, actions, result, feedback);
  programView = {running, result, start, stop, feedback};
}

const renderers = {status: makeStatus, camera: makeCamera, program: makeProgram};

function renderDashboard() {
  show($('page-title'), layout.title);
  document.title = layout.title;
  const widgets = $('widgets');
  cameraView?.previewAbort?.abort();
  widgets.replaceChildren();
  if (cameraView?.download.hasAttribute('href')) URL.revokeObjectURL(cameraView.download.href);
  statusView = cameraView = programView = null;
  for (const [index, widget] of layout.widgets.entries()) {
    const section = element('section', '', 'panel');
    const heading = element('h2', widget.label);
    heading.id = 'widget-title-' + index;
    section.setAttribute('aria-labelledby', heading.id);
    section.append(heading);
    renderers[widget.type](section);
    widgets.append(section);
  }
  updateStatus();
}

function updateStatus() {
  const canEdit = state?.editable === true;
  $('edit').disabled = !layout;
  $('access').hidden = !canEdit;
  $('save').disabled = saving || !canEdit;
  if (statusView) {
    for (const field of ['board', 'firmware', 'ip']) show(statusView[field], state?.[field] || '—');
  }
  if (cameraView) {
    const hasCamera = state?.camera === true;
    const available = hasCamera && state?.camera_available !== false;
    cameraView.toggle.disabled = !available;
    cameraView.mode.disabled = !available;
    cameraView.fps.disabled = !available;
    cameraView.shoot.disabled = !available || Boolean(cameraView.shooting);
    if (!available) {
      cameraView.previewAbort?.abort();
      cameraView.canvas.hidden = true;
      show(cameraView.caption, !state ? '正在查询设备' : hasCamera ? '网页取帧已暂停' : '相机未启用');
    }
  }
  if (programView) {
    const saved = state?.program_saved === true;
    const running = state?.program_running === true;
    const text = !state ? '正在查询设备' : running ? '运行中' : saved ? '已保存，可启动' : '未保存板端程序';
    show(programView.running, text);
    show(programView.result, typeof state?.program_action_result === 'string' ? state.program_action_result : '');
    programView.start.disabled = sendingProgram || !canEdit || !saved || running;
    programView.stop.disabled = sendingProgram || !canEdit || !running;
  }
}

async function refreshStatus() {
  if (statusTask) return statusTask;
  statusTask = (async () => {
    try {
      const next = await request('/api/status');
      if (!next || typeof next !== 'object' || typeof next.camera !== 'boolean') throw Error('设备状态格式异常');
      state = next;
      show($('connection'), next.ip ? '在线 · ' + next.ip : '在线');
      if (!layout) {
        const nextLayout = await request('/api/dashboard');
        if (!validLayout(nextLayout)) throw Error('面板配置格式异常');
        layout = nextLayout;
        renderDashboard();
      }
    } catch (error) {
      if (!cameraView?.streaming) state = null;
      show($('connection'), error.name === 'AbortError' ? '状态查询超时，正在重试' : '状态查询失败，正在重试');
    } finally {
      updateStatus();
    }
  })();
  try {
    await statusTask;
  } finally {
    statusTask = null;
  }
}

async function sendProgram(action) {
  if (!programView || sendingProgram) return;
  const view = programView;
  sendingProgram = true;
  updateStatus();
  try {
    await post('/api/program', {action});
    show(view.feedback, action === 'start' ? '已提交启动请求' : '已提交停止请求');
    await refreshStatus();
  } catch (error) {
    show(view.feedback, error.name === 'AbortError' ? '等待设备响应超时' : error.message);
  } finally {
    sendingProgram = false;
    updateStatus();
  }
}

function renderEditor() {
  const widgets = $('editor-widgets');
  widgets.replaceChildren();
  draft.widgets.forEach((widget, index) => {
    const row = element('div', '', 'row');
    const label = element('label', widgetNames[widget.type] + '名称');
    const input = element('input');
    input.type = 'text';
    input.value = widget.label;
    input.required = true;
    input.maxLength = 32;
    input.addEventListener('input', () => { widget.label = input.value; });
    label.append(input);
    const move = offset => {
      const other = index + offset;
      [draft.widgets[index], draft.widgets[other]] = [draft.widgets[other], draft.widgets[index]];
      renderEditor();
      widgets.children[other].querySelector('input').focus();
    };
    const up = button('上移', () => move(-1));
    const down = button('下移', () => move(1));
    const remove = button('移除', () => {
      draft.widgets.splice(index, 1);
      renderEditor();
      $('new-widget').focus();
    });
    for (const control of [up, down, remove]) {
      control.setAttribute('aria-label', control.textContent + widgetNames[widget.type]);
    }
    up.disabled = index === 0;
    down.disabled = index === draft.widgets.length - 1;
    remove.disabled = draft.widgets.length === 1;
    row.append(label, up, down, remove);
    const item = element('li');
    item.append(row);
    widgets.append(item);
  });
  const choices = $('new-widget');
  choices.replaceChildren();
  for (const [type, label] of Object.entries(widgetNames)) {
    if (draft.widgets.some(widget => widget.type === type)) continue;
    const option = element('option', label);
    option.value = type;
    choices.append(option);
  }
  $('add-widget').hidden = choices.options.length === 0;
}

function openEditor() {
  if (!layout || saving) return;
  draft = copyLayout(layout);
  $('layout-title').value = layout.title;
  show($('edit-feedback'), state?.editable ? '' : '设备尚未启用网页写入，当前面板可查看。');
  $('editor').hidden = false;
  $('edit').setAttribute('aria-expanded', 'true');
  renderEditor();
  $('layout-title').focus();
}

function closeEditor() {
  $('editor').hidden = true;
  $('edit').setAttribute('aria-expanded', 'false');
  draft = null;
  $('edit').focus();
}

$('edit').addEventListener('click', () => {
  if (saving) return;
  if (draft) closeEditor();
  else openEditor();
});
$('cancel').addEventListener('click', closeEditor);
$('add').addEventListener('click', () => {
  const type = $('new-widget').value;
  if (!draft || !Object.hasOwn(widgetNames, type) || draft.widgets.some(widget => widget.type === type)) return;
  draft.widgets.push({type, label: widgetNames[type]});
  renderEditor();
  $('editor-widgets').lastElementChild.querySelector('input').focus();
});

$('layout-form').addEventListener('submit', async event => {
  event.preventDefault();
  if (!draft || saving || !state?.editable) return;
  const next = copyLayout(draft);
  next.title = $('layout-title').value.trim();
  next.widgets.forEach(widget => { widget.label = widget.label.trim(); });
  if (!validLayout(next)) {
    show($('edit-feedback'), '请输入有效名称。页面名称最多 48 个 UTF-8 字节，模块名称最多 32 个。');
    return;
  }
  saving = true;
  $('cancel').disabled = true;
  updateStatus();
  try {
    show($('edit-feedback'), '正在保存');
    await post('/api/dashboard', next);
    for (let attempt = 0; attempt < 6; attempt++) {
      const saved = await request('/api/dashboard');
      if (validLayout(saved) && sameLayout(next, saved)) {
        layout = saved;
        renderDashboard();
        closeEditor();
        return;
      }
      await new Promise(resolve => setTimeout(resolve, 250));
    }
    show($('edit-feedback'), '设备已接收请求，还未确认保存。');
  } catch (error) {
    show($('edit-feedback'), error.name === 'AbortError' ? '等待设备响应超时' : error.message);
  } finally {
    saving = false;
    $('cancel').disabled = false;
    updateStatus();
  }
});

const crcTable = Uint32Array.from({length: 256}, (_, value) => {
  for (let i = 0; i < 8; i++) value = (value >>> 1) ^ ((value & 1) ? 0xedb88320 : 0);
  return value >>> 0;
});

function cameraReader(response) {
  const reader = response.body.getReader();
  let chunk = new Uint8Array(0), offset = 0, complete = false;
  return {
    async read(size, allowEnd = false, onProgress) {
      const raw = new Uint8Array(size);
      let received = 0;
      while (received < size) {
        if (offset === chunk.length) {
          const {done, value} = await reader.read();
          if (done) {
            complete = true;
            if (allowEnd && received === 0) return null;
            throw Error('帧长度异常');
          }
          chunk = value;
          offset = 0;
        }
        const copied = Math.min(chunk.length - offset, size - received);
        raw.set(chunk.subarray(offset, offset + copied), received);
        offset += copied;
        received += copied;
        if (onProgress) onProgress(Math.floor(received / size * 100));
      }
      return raw;
    },
    cancel() { return reader.cancel().catch(() => {}); },
    async close() {
      if (!complete) await reader.cancel().catch(() => {});
      reader.releaseLock();
    }
  };
}

function frameCrc(raw) {
  let crc = 0xffffffff;
  for (const byte of raw) crc = (crc >>> 8) ^ crcTable[(crc ^ byte) & 255];
  return (crc ^ 0xffffffff) >>> 0;
}

async function readFrame(response, size, onProgress) {
  const reader = cameraReader(response);
  try {
    const raw = await reader.read(size, false, onProgress);
    if (await reader.read(1, true)) throw Error('帧长度异常');
    const expected = response.headers.get('X-Camera-Crc32');
    if (expected === null || !/^\d+$/.test(expected) || frameCrc(raw) !== Number(expected))
      throw Error('帧校验失败');
    return raw;
  } finally {
    await reader.close();
  }
}

async function decodeFrame(response, maxWidth = 320, maxHeight = 240, onProgress) {
  const headers = response.headers;
  const width = Number(headers.get('X-Camera-Width'));
  const height = Number(headers.get('X-Camera-Height'));
  const stride = Number(headers.get('X-Camera-Stride'));
  const size = Number(headers.get('X-Camera-Bytes') ?? headers.get('Content-Length'));
  if (headers.get('X-Camera-Format') !== 'rgb565' || headers.get('X-Camera-Byte-Order') !== 'big' ||
      !Number.isInteger(width) || !Number.isInteger(height) || width < 1 || height < 1 ||
      width > maxWidth || height > maxHeight || stride !== width * 2 || size !== height * stride) {
    throw Error('帧格式异常');
  }
  return {width, height, raw: await readFrame(response, size, onProgress)};
}

async function downloadJpeg(response, width, height, onProgress) {
  const headers = response.headers;
  const size = Number(headers.get('X-Camera-Bytes'));
  if (headers.get('X-Camera-Format') !== 'jpeg' || headers.get('Content-Type') !== 'image/jpeg' ||
      Number(headers.get('X-Camera-Width')) !== width || Number(headers.get('X-Camera-Height')) !== height ||
      !Number.isInteger(size) || size < 4 || size > 1024 * 1024)
    throw Error('JPEG 照片格式或尺寸异常');
  const raw = await readFrame(response, size, onProgress);
  return new Blob([raw], {type: 'image/jpeg'});
}

async function decodeCameraStream(response, view, mode, mayDraw, refreshTimeout) {
  const headers = response.headers;
  const jpeg = mode === 'jpeg';
  const [width, height] = jpeg ? [320, 240] : mode.split('x').map(Number);
  if (headers.get('X-Camera-Stream') !== 'latest-v1' ||
      headers.get('X-Camera-Format') !== (jpeg ? 'jpeg' : 'rgb565') ||
      headers.get('Content-Type') !== 'application/octet-stream' ||
      Number(headers.get('X-Camera-Width')) !== width || Number(headers.get('X-Camera-Height')) !== height ||
      (!jpeg && (headers.get('X-Camera-Byte-Order') !== 'big' ||
                 Number(headers.get('X-Camera-Stride')) !== width * 2)))
    throw Error('视频流格式异常');

  const reader = cameraReader(response);
  let latest = null, decoding = null, decodeError = null, ended = false, previousSequence = 0;
  let drawTimer = null;
  function decodeLatest() {
    if (decoding || drawTimer !== null || !latest || ended || !mayDraw()) return;
    const remaining = view.nextDraw - performance.now();
    if (remaining > 0) {
      drawTimer = setTimeout(() => {
        drawTimer = null;
        decodeLatest();
      }, remaining);
      return;
    }
    const raw = latest;
    latest = null;
    decoding = (async () => {
      if (!jpeg) {
        drawFrame(view, {width, height, raw});
        return;
      }
      const bitmap = await createImageBitmap(new Blob([raw], {type: 'image/jpeg'}));
      try {
        if (bitmap.width !== width || bitmap.height !== height) throw Error('JPEG 尺寸与回执不同');
        if (mayDraw()) drawFrame(view, {width, height, bitmap});
      } finally {
        bitmap.close();
      }
    })().catch(error => {
      decodeError = error;
      ended = true;
      return reader.cancel();
    }).finally(() => {
      decoding = null;
      decodeLatest();
    });
  }

  try {
    while (mayDraw() && !ended) {
      const record = await reader.read(12, true);
      if (!record) throw decodeError ?? Error('视频流已断开');
      const fields = new DataView(record.buffer);
      const size = fields.getUint32(0);
      const sequence = fields.getUint32(8);
      if (jpeg ? size < 4 || size > 160 * 1024 : size !== width * height * 2)
        throw Error('流帧长度异常');
      if (!sequence || (previousSequence && ((sequence - previousSequence) | 0) <= 0))
        throw Error('流帧编号异常');
      previousSequence = sequence;
      const raw = await reader.read(size);
      if (frameCrc(raw) !== fields.getUint32(4)) throw Error('帧校验失败');
      refreshTimeout();
      latest = raw;
      decodeLatest();
    }
    if (decodeError) throw decodeError;
  } finally {
    ended = true;
    latest = null;
    if (drawTimer !== null) clearTimeout(drawTimer);
    await reader.close();
    if (decoding) await decoding;
  }
}

function paintCamera(canvas, {width, height, raw, bitmap}) {
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  const context = canvas.getContext('2d');
  if (bitmap) {
    context.drawImage(bitmap, 0, 0);
    return;
  }
  const image = context.createImageData(width, height);
  const pixels = image.data;
  for (let i = 0, j = 0; i < raw.length; i += 2, j += 4) {
    const sample = (raw[i] << 8) | raw[i + 1];
    const red = sample >>> 11, green = (sample >>> 5) & 63, blue = sample & 31;
    pixels[j] = (red << 3) | (red >>> 2);
    pixels[j + 1] = Math.round(((green << 2) | (green >>> 4)) * 0.94);
    pixels[j + 2] = (blue << 3) | (blue >>> 2);
    pixels[j + 3] = 255;
  }
  context.putImageData(image, 0, 0);
}

function drawFrame(view, frame) {
  paintCamera(view.canvas, frame);
  const {width, height} = frame;
  const canvas = view.canvas;
  canvas.hidden = false;
  view.count++;
  const now = performance.now();
  if (previewFps) {
    const interval = 1000 / previewFps;
    const scheduled = view.nextDraw + interval;
    view.nextDraw = view.nextDraw && scheduled > now ? scheduled : now + interval;
  } else {
    view.nextDraw = 0;
  }
  const elapsed = now - view.since;
  if (elapsed >= 1000) {
    const format = frame.bitmap ? 'JPEG' : 'RGB565';
    show(view.caption, width + '×' + height + ' ' + format + ' · ' + (view.count * 1000 / elapsed).toFixed(1) + ' 帧/秒');
    view.count = 0;
    view.since = now;
  }
}

async function takePhoto(view) {
  if (view.shooting) return;
  view.shooting = true;
  view.previewAbort?.abort();
  view.shoot.disabled = true;
  view.photoSize.disabled = true;
  view.photoFormat.disabled = true;
  const selected = view.photoSize.value;
  const jpeg = view.photoFormat.value === 'jpeg';
  const [width, height] = selected.split('x').map(Number);
  const dimensions = width + '×' + height;
  show(view.feedback, '正在拍摄 ' + dimensions);
  try {
    if (view.pending) await view.pending.catch(() => {});
    if (statusTask) await statusTask.catch(() => {});
    const path = '/photo?size=' + selected + (jpeg ? '&format=jpeg' : '');
    const progress = percent => show(view.feedback, '正在接收 ' + dimensions + ' · ' + percent + '%');
    const image = await request(path, {}, async response => {
      if (jpeg) return downloadJpeg(response, width, height, progress);
      const frame = await decodeFrame(response, width, height, progress);
      if (frame.width !== width || frame.height !== height) throw Error('相机未返回所选原始尺寸');
      const photo = element('canvas');
      paintCamera(photo, frame);
      const png = await new Promise(resolve => photo.toBlob(resolve, 'image/png'));
      if (!png) throw Error('PNG 编码失败');
      return png;
    }, 180000);
    if (view !== cameraView) return;
    if (view.download.hasAttribute('href')) URL.revokeObjectURL(view.download.href);
    view.download.href = URL.createObjectURL(image);
    view.download.download = 'esp32-cam-' + selected + '-' + new Date().toISOString().replaceAll(':', '-').slice(0, 19) +
      (jpeg ? '.jpg' : '.png');
    view.download.hidden = false;
    view.download.click();
    show(view.feedback, '已生成 ' + dimensions + (jpeg ? ' JPEG' : ' PNG'));
  } catch (error) {
    show(view.feedback, error.name === 'AbortError' ? '拍照超时，请重试' : '拍照失败：' + error.message);
  } finally {
    view.shooting = false;
    view.photoSize.disabled = false;
    view.photoFormat.disabled = false;
    updateStatus();
  }
}

async function preview() {
  const view = cameraView;
  if (!view || !state?.camera || state.camera_available === false || !view.playing ||
      view.shooting || statusTask || document.hidden) {
    setTimeout(preview, 250);
    return;
  }
  const selected = view.mode.value;
  const jpeg = selected === 'jpeg';
  const controller = new AbortController();
  view.previewAbort = controller;
  view.streaming = true;
  const options = {signal: controller.signal};
  let delay = 10;
  const mayDraw = () => !controller.signal.aborted && view === cameraView && state?.camera && state.camera_available !== false &&
    view.playing && !view.shooting && !document.hidden && selected === view.mode.value;
  try {
    if (view.canvas.hidden) show(view.caption, '正在接收');
    const path = jpeg ? '/stream' : '/stream?format=rgb565&size=' + selected;
    view.pending = request(path, options,
      (response, refreshTimeout) => decodeCameraStream(response, view, selected, mayDraw, refreshTimeout),
      8500, true);
    await view.pending;
  } catch (error) {
    if (!controller.signal.aborted && mayDraw()) {
      if (jpeg && error.code === 'CAMERA_FORMAT_UNSUPPORTED') {
        previewMode = view.mode.value = '320x240';
        show(view.caption, '相机不支持 JPEG，已切换到 RGB565');
      } else if (error.code === 'CAMERA_QVGA_UNAVAILABLE') {
        previewMode = view.mode.value = '160x120';
        show(view.caption, '320×240 暂不可用，已选择 160×120');
      } else if (error.code === 'CAMERA_SENSOR_MISMATCH') {
        show(view.caption, '相机型号与板端预设不符');
      } else if (error.code === 'CAMERA_STREAM_BUSY') {
        show(view.caption, '两个观看连接都在使用中，正在重试');
      } else if (error.code === 'CAMERA_STREAM_FORMAT_BUSY') {
        show(view.caption, '其他连接正在使用不同的预览格式或尺寸，正在重试');
      } else {
        show(view.caption, '暂未收到画面，正在重试');
      }
      view.count = 0;
      view.since = performance.now();
    }
    if (!controller.signal.aborted) delay = 1000;
  } finally {
    view.previewAbort = null;
    view.pending = null;
    view.streaming = false;
  }
  setTimeout(preview, delay);
}

async function poll() {
  if (!document.hidden) {
    if (cameraView?.pending && !cameraView.streaming) await cameraView.pending.catch(() => {});
    if (!cameraView?.shooting) await refreshStatus();
  }
  setTimeout(poll, 2000);
}

document.addEventListener('visibilitychange', () => {
  if (document.hidden) cameraView?.previewAbort?.abort();
});
poll();
preview();
</script>
</body>
</html>)HTML";

}  // namespace ai_maker
