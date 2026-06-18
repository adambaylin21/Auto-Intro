(() => {
  const grid = document.getElementById('grid');
  const empty = document.getElementById('empty');
  const alertEl = document.getElementById('alert');

  function showAlert(msg, type = 'error') {
    alertEl.innerHTML = `<div class="alert ${type}">${escapeHtml(msg)}</div>`;
    setTimeout(() => { if (alertEl.innerHTML.includes(escapeHtml(msg))) alertEl.innerHTML = ''; }, 4000);
  }
  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  }

  async function load() {
    try {
      const res = await fetch('/api/templates');
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      render(await res.json());
    } catch (e) { showAlert('Không tải được danh sách: ' + e.message); }
  }

  function render(items) {
    grid.innerHTML = '';
    if (!items.length) { empty.style.display = ''; return; }
    empty.style.display = 'none';
    for (const t of items) {
      const card = document.createElement('div');
      card.className = 'template-card';
      card.innerHTML = `
        <div class="thumb" style="background-image: url('/files/${t.background_image}')"></div>
        <div class="meta">
          <div class="meta-row">
            <div class="name">${escapeHtml(t.name)}</div>
            <div class="dims">${t.canvas.width}×${t.canvas.height}px</div>
          </div>
          <div class="actions">
            <a href="/editor?name=${encodeURIComponent(t.name)}"><button>Edit</button></a>
            <button data-action="render" data-name="${escapeHtml(t.name)}">Render</button>
            <button class="danger" data-action="delete" data-name="${escapeHtml(t.name)}">Xoá</button>
          </div>
        </div>`;
      grid.appendChild(card);
    }
  }

  grid.addEventListener('click', async (ev) => {
    const btn = ev.target.closest('button[data-action]');
    if (!btn) return;
    const action = btn.dataset.action;
    const tname = btn.dataset.name;
    if (action === 'delete') {
      if (!confirm(`Xoá template "${tname}"? Ảnh nền và ảnh đã render cũng bị xoá.`)) return;
      try {
        const res = await fetch(`/api/templates/${encodeURIComponent(tname)}`, { method: 'DELETE' });
        if (!res.ok && res.status !== 204) throw new Error(await res.text());
        load();
      } catch (e) { showAlert('Lỗi xoá: ' + e.message); }
    }
    if (action === 'render') {
      const text = prompt(`Nhập text cho template "${tname}":`, '');
      if (text === null) return;
      try {
        const res = await fetch(`/api/templates/${encodeURIComponent(tname)}/render`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
        showAlert(`Đã render: ${data.path}`, 'success');
        window.open(data.url, '_blank');
      } catch (e) { showAlert('Lỗi render: ' + e.message); }
    }
  });

  const modal = document.getElementById('modal');
  const inpName = document.getElementById('new-name');
  const inpImage = document.getElementById('new-image');
  const modalErr = document.getElementById('modal-error');

  function openModal() {
    inpName.value = ''; inpImage.value = '';
    modalErr.style.display = 'none';
    modal.style.display = 'flex';
    setTimeout(() => inpName.focus(), 0);
  }
  function closeModal() { modal.style.display = 'none'; }
  function showModalErr(msg) { modalErr.textContent = msg; modalErr.style.display = ''; }

  document.getElementById('btn-new').addEventListener('click', openModal);
  document.getElementById('modal-cancel').addEventListener('click', closeModal);
  modal.addEventListener('click', (e) => { if (e.target === modal) closeModal(); });

  document.getElementById('modal-create').addEventListener('click', async () => {
    const tname = inpName.value.trim();
    const file = inpImage.files[0];
    if (!tname) return showModalErr('Cần nhập tên template.');
    if (!file) return showModalErr('Cần chọn ảnh nền.');
    const btn = document.getElementById('modal-create');
    btn.disabled = true; btn.textContent = 'Đang tạo...';
    try {
      const fd = new FormData();
      fd.append('image', file);
      fd.append('config', JSON.stringify({ name: tname, canvas: null, text: null }));
      const res = await fetch('/api/templates', { method: 'POST', body: fd });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || `HTTP ${res.status}`);
      closeModal();
      location.href = `/editor?name=${encodeURIComponent(tname)}`;
    } catch (e) {
      showModalErr(e.message);
    } finally {
      btn.disabled = false; btn.textContent = 'Tạo';
    }
  });

  load();
})();
