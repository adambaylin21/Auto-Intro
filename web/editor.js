(() => {
  const $ = (id) => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  const name = params.get('name');

  const els = {
    title: $('title'),
    status: $('status'),
    alert: $('alert'),
    btnSave: $('btn-save'),
    btnDelete: $('btn-delete'),
    btnPreview: $('btn-preview'),
    btnBatch: $('btn-batch'),
    sampleText: $('sample-text'),
    font: $('font-select'),
    size: $('size'),
    lineHeight: $('line-height'),
    color: $('color'),
    colorHex: $('color-hex'),
    uppercase: $('uppercase'),
    xAlign: $('x-align'),
    yAlign: $('y-align'),
    x: $('x'),
    y: $('y'),
    maxWidth: $('max-width'),
    bgUpload: $('bg-upload'),
    batchTexts: $('batch-texts'),
    batchResults: $('batch-results'),
    batchResultsUl: document.querySelector('#batch-results ul'),
    canvasSize: $('canvas-size'),
    stage: $('stage'),
    frame: $('frame'),
    bg: $('bg'),
    overlay: $('overlay'),
    placeholder: $('placeholder'),
  };

  let template = null;
  let saveTimer = null;
  let dragging = false;
  let dragStart = null;
  let bgUrl = '';

  function showAlert(msg, type = 'error') {
    els.alert.innerHTML = `<div class="alert ${type}">${escapeHtml(msg)}</div>`;
    if (type === 'success') {
      setTimeout(() => {
        if (els.alert.innerHTML.includes(escapeHtml(msg))) els.alert.innerHTML = '';
      }, 3000);
    }
  }
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }
  function setStatus(msg) { els.status.textContent = msg || ''; }

  async function init() {
    if (!name) {
      showAlert('Thiếu tên template trong URL. Quay lại trang Templates để tạo mới.');
      return;
    }
    els.title.textContent = name;
    try {
      const [tplRes, fontsRes] = await Promise.all([
        fetch(`/api/templates/${encodeURIComponent(name)}`),
        fetch('/api/fonts'),
      ]);
      if (!tplRes.ok) throw new Error((await tplRes.json()).detail || `HTTP ${tplRes.status}`);
      if (!fontsRes.ok) throw new Error(`Failed to load fonts: HTTP ${fontsRes.status}`);
      template = await tplRes.json();
      const fonts = (await fontsRes.json()).fonts;
      populateFonts(fonts);
      populateForm();
      loadBackground();
    } catch (e) {
      showAlert('Lỗi tải template: ' + e.message);
    }
  }

  function populateFonts(fonts) {
    els.font.innerHTML = '';
    for (const f of fonts) {
      const opt = document.createElement('option');
      opt.value = f;
      opt.textContent = f;
      els.font.appendChild(opt);
    }
  }

  function populateForm() {
    const t = template.text;
    els.font.value = t.font;
    els.size.value = t.size;
    els.lineHeight.value = t.line_height;
   els.color.value = t.color;
   els.colorHex.value = t.color;
    els.uppercase.checked = !!t.uppercase;
   setSegActive(els.xAlign, t.x_align);
    setSegActive(els.yAlign, t.y_align);
    els.x.value = t.x;
    els.y.value = t.y;
    els.maxWidth.value = t.max_width;
    els.canvasSize.textContent = `${template.canvas.width}×${template.canvas.height}`;
    updateOverlay();
  }

  function setSegActive(seg, value) {
    for (const b of seg.querySelectorAll('button')) {
      b.classList.toggle('active', b.dataset.value === value);
    }
  }

  // ---------------------------------------------------------- background
  function loadBackground() {
    if (!template.background_image) {
      els.placeholder.style.display = '';
      els.frame.style.display = 'none';
      return;
    }
    els.placeholder.style.display = 'none';
    els.frame.style.display = '';

    bgUrl = `/files/${template.background_image}?t=${Date.now()}`;

    // Use the image as a CSS background on the frame so it fills exactly.
    els.frame.style.backgroundImage = `url("${bgUrl}")`;

    // Keep the <img> in sync (used only as a fallback / drag source) but hide it
    // visually so it never causes layout confusion.
    els.bg.onload = () => {
      const isDefault = template.canvas.width === 1920 && template.canvas.height === 1080;
      if (isDefault && (els.bg.naturalWidth !== 1920 || els.bg.naturalHeight !== 1080)
          && els.bg.naturalWidth > 0 && els.bg.naturalHeight > 0) {
        template.canvas = { width: els.bg.naturalWidth, height: els.bg.naturalHeight };
        els.canvasSize.textContent = `${template.canvas.width}×${template.canvas.height}`;
      }
      sizeFrame();
      updateOverlay();
    };
    els.bg.onerror = () => {
      showAlert('Không load được ảnh nền: ' + template.background_image);
    };
    els.bg.src = bgUrl;

    sizeFrame();
    updateOverlay();
  }

  function sizeFrame() {
    if (!template) return;
    const stageRect = els.stage.getBoundingClientRect();
    const padding = 48;
    const availW = Math.max(160, stageRect.width - padding);
    const availH = Math.max(160, stageRect.height - padding);
    const imgAR = template.canvas.width / template.canvas.height;
    let w = availW;
    let h = w / imgAR;
    if (h > availH) { h = availH; w = h * imgAR; }
    w = Math.max(40, w);
    h = Math.max(40, h);
    els.frame.style.width = `${w}px`;
    els.frame.style.height = `${h}px`;
  }

  // ---------------------------------------------------------- overlay
  function transformFor(xAlign, yAlign) {
    const tx = xAlign === 'left' ? '0' : xAlign === 'right' ? '-100%' : '-50%';
    const ty = yAlign === 'top' ? '0' : yAlign === 'bottom' ? '-100%' : '-50%';
    return `translate(${tx}, ${ty})`;
  }

  function updateOverlay() {
    if (!template) return;
    const t = template.text;
    const cw = template.canvas.width;
    const ch = template.canvas.height;
    const left = (t.x / cw) * 100;
    const top = (t.y / ch) * 100;
    const widthPct = t.max_width > 0 ? (t.max_width / cw) * 100 : 100;

    const frameW = els.frame.clientWidth || 1;
    const scale = frameW / cw;
    const fontPx = Math.max(1, Math.round(t.size * scale));
    const lineHeightPx = Math.max(1, Math.round(t.size * t.line_height * scale));

    els.overlay.style.left = `${left}%`;
    els.overlay.style.top = `${top}%`;
    els.overlay.style.width = `${widthPct}%`;
    els.overlay.style.transform = transformFor(t.x_align, t.y_align);
    els.overlay.style.color = t.color;
    els.overlay.style.fontFamily = `"${t.font}", "DejaVu Sans", sans-serif`;
    els.overlay.style.fontSize = `${fontPx}px`;
    els.overlay.style.lineHeight = `${lineHeightPx}px`;
    els.overlay.style.fontWeight = isBoldFamily(t.font) ? '700' : '400';
    els.overlay.style.fontStyle = isItalicFamily(t.font) ? 'italic' : 'normal';
    els.overlay.style.textAlign = t.x_align;
    els.overlay.style.wordBreak = t.max_width > 0 ? 'break-word' : 'normal';
    els.overlay.style.whiteSpace = t.max_width > 0 ? 'pre-wrap' : 'pre';
   els.overlay.textContent = els.sampleText.value || ' ';
    els.overlay.style.textTransform = t.uppercase ? 'uppercase' : 'none';
 }

  function isBoldFamily(n) { return /bold/i.test(n); }
  function isItalicFamily(n) { return /italic|oblique/i.test(n); }

  // ---------------------------------------------------------- drag & drop
  function onOverlayMouseDown(ev) {
    if (!template) return;
    ev.preventDefault();
    const cw = template.canvas.width;
    const frameW = els.frame.clientWidth;
    const scale = frameW / cw;
    dragging = true;
    els.overlay.classList.add('dragging');
    dragStart = { mouseX: ev.clientX, mouseY: ev.clientY, anchorX: template.text.x, anchorY: template.text.y, scale };
  }
  function onDocMouseMove(ev) {
    if (!dragging || !template) return;
    const dx = (ev.clientX - dragStart.mouseX) / dragStart.scale;
    const dy = (ev.clientY - dragStart.mouseY) / dragStart.scale;
    const newX = Math.max(0, Math.min(template.canvas.width, Math.round(dragStart.anchorX + dx)));
    const newY = Math.max(0, Math.min(template.canvas.height, Math.round(dragStart.anchorY + dy)));
    template.text.x = newX;
    template.text.y = newY;
    els.x.value = newX;
    els.y.value = newY;
    updateOverlay();
  }
  function onDocMouseUp() {
    if (!dragging) return;
    dragging = false;
    els.overlay.classList.remove('dragging');
    scheduleAutoSave();
  }

  // ---------------------------------------------------------- form binding
  function bindForm() {
    els.sampleText.addEventListener('input', updateOverlay);

    els.font.addEventListener('change', () => { template.text.font = els.font.value; updateOverlay(); scheduleAutoSave(); });
    els.size.addEventListener('input', () => { template.text.size = parseInt(els.size.value, 10) || 1; updateOverlay(); scheduleAutoSave(); });
    els.lineHeight.addEventListener('input', () => { template.text.line_height = parseFloat(els.lineHeight.value) || 1; updateOverlay(); scheduleAutoSave(); });

    els.color.addEventListener('input', () => {
      template.text.color = els.color.value.toUpperCase();
      els.colorHex.value = template.text.color;
      updateOverlay(); scheduleAutoSave();
    });
    els.colorHex.addEventListener('change', () => {
      const v = els.colorHex.value.trim().toUpperCase();
      if (/^#[0-9A-F]{6}$/.test(v)) {
        template.text.color = v; els.color.value = v; updateOverlay(); scheduleAutoSave();
      } else { els.colorHex.value = template.text.color; }
   });

    els.uppercase.addEventListener('change', () => { template.text.uppercase = els.uppercase.checked; updateOverlay(); scheduleAutoSave(); });

   for (const b of els.xAlign.querySelectorAll('button')) {
      b.addEventListener('click', () => {
        template.text.x_align = b.dataset.value;
        setSegActive(els.xAlign, b.dataset.value);
        updateOverlay(); scheduleAutoSave();
      });
    }
    for (const b of els.yAlign.querySelectorAll('button')) {
      b.addEventListener('click', () => {
        template.text.y_align = b.dataset.value;
        setSegActive(els.yAlign, b.dataset.value);
        updateOverlay(); scheduleAutoSave();
      });
    }

    els.x.addEventListener('input', () => { template.text.x = parseInt(els.x.value, 10) || 0; updateOverlay(); scheduleAutoSave(); });
    els.y.addEventListener('input', () => { template.text.y = parseInt(els.y.value, 10) || 0; updateOverlay(); scheduleAutoSave(); });
    els.maxWidth.addEventListener('input', () => { template.text.max_width = parseInt(els.maxWidth.value, 10) || 0; updateOverlay(); scheduleAutoSave(); });

    els.btnSave.addEventListener('click', () => save(true));
    els.btnDelete.addEventListener('click', deleteTemplate);
    els.btnPreview.addEventListener('click', renderPreview);
    els.btnBatch.addEventListener('click', renderBatch);
  }

  function scheduleAutoSave() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => save(false), 1200);
  }

  async function save(manual) {
    if (!template) return;
    const btn = els.btnSave;
    const prev = btn.textContent;
    if (manual) { btn.disabled = true; btn.textContent = 'Đang lưu...'; setStatus('Đang lưu...'); }
    try {
      const fd = new FormData();
      fd.append('config', JSON.stringify({ canvas: template.canvas, text: template.text }));
      const file = els.bgUpload.files[0];
      if (file) fd.append('image', file);
      const res = await fetch(`/api/templates/${encodeURIComponent(name)}`, { method: 'PUT', body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      template = data;
      if (file) { els.bgUpload.value = ''; loadBackground(); }
      if (manual) showAlert('Đã lưu template.', 'success');
      setStatus(`Đã lưu ${new Date().toLocaleTimeString()}`);
    } catch (e) {
      showAlert('Lỗi lưu: ' + e.message);
    } finally {
      if (manual) { btn.disabled = false; btn.textContent = prev; }
    }
  }

  async function deleteTemplate() {
    if (!confirm(`Xoá template "${name}"?`)) return;
    try {
      const res = await fetch(`/api/templates/${encodeURIComponent(name)}`, { method: 'DELETE' });
      if (!res.ok && res.status !== 204) throw new Error(await res.text());
      location.href = '/';
    } catch (e) { showAlert('Lỗi xoá: ' + e.message); }
  }

  async function renderPreview() {
    if (!template) return;
    const text = els.sampleText.value;
    setStatus('Đang render preview...');
    try {
      const res = await fetch(`/api/templates/${encodeURIComponent(name)}/preview`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text }),
      });
      if (!res.ok) throw new Error(await res.text());
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      window.open(url, '_blank');
      setStatus('');
    } catch (e) { setStatus(''); showAlert('Lỗi render: ' + e.message); }
  }

  async function renderBatch() {
    const raw = els.batchTexts.value;
    const texts = raw.split('\n').map(s => s.trim()).filter(Boolean);
    if (!texts.length) return showAlert('Chưa nhập text nào.');
    setStatus(`Đang render ${texts.length} ảnh...`);
    els.btnBatch.disabled = true;
    try {
      const res = await fetch(`/api/templates/${encodeURIComponent(name)}/render-batch`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ texts }),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      els.batchResults.style.display = '';
      els.batchResultsUl.innerHTML = '';
      for (const f of data.paths) {
        const li = document.createElement('li');
        li.innerHTML = `<span class="check">✓</span><a href="${f.url}" target="_blank">${escapeHtml(f.path)}</a>`;
        els.batchResultsUl.appendChild(li);
      }
      setStatus(`Đã tạo ${data.paths.length} ảnh.`);
    } catch (e) {
      showAlert('Lỗi batch: ' + e.message);
      setStatus('');
    } finally {
      els.btnBatch.disabled = false;
    }
  }

  window.addEventListener('resize', () => { sizeFrame(); updateOverlay(); });
  document.addEventListener('mousemove', onDocMouseMove);
  document.addEventListener('mouseup', onDocMouseUp);
  els.overlay.addEventListener('mousedown', onOverlayMouseDown);

  bindForm();
  init();
})();
