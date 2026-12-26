(() => {
  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  // Mobile navigation drawer.
  const sidebar = $('#sidebar');
  const scrim = $('#sidebarScrim');
  const menuToggle = $('#menuToggle');
  const closeSidebar = () => {
    sidebar?.classList.remove('open');
    scrim?.classList.remove('show');
    document.body.classList.remove('drawer-open');
  };
  menuToggle?.addEventListener('click', () => {
    sidebar?.classList.toggle('open');
    scrim?.classList.toggle('show');
    document.body.classList.toggle('drawer-open');
  });
  scrim?.addEventListener('click', closeSidebar);
  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') closeSidebar();
  });

  // Dismissible flash notifications.
  $$('.flash-close').forEach((button) => {
    button.addEventListener('click', () => button.closest('.flash')?.remove());
  });

  // Password visibility toggle on the sign-in page.
  $$('[data-toggle-password]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const visible = input.type === 'text';
      input.type = visible ? 'password' : 'text';
      button.textContent = visible ? 'Show' : 'Hide';
    });
  });

  // Expand an academic-year fee ledger in the student 360 profile.
  $$('[data-expand]').forEach((button) => {
    button.addEventListener('click', () => {
      const target = document.getElementById(button.dataset.expand);
      if (!target) return;
      const expanded = target.classList.toggle('open');
      button.classList.toggle('open', expanded);
      button.innerHTML = expanded ? 'Hide details <svg class="icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>' : 'View details <svg class="icon" width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="m9 18 6-6-6-6"/></svg>';
    });
  });

  // Reveal the inline payment form only when requested.
  $$('[data-payment-toggle]').forEach((button) => {
    button.addEventListener('click', () => {
      const target = document.getElementById(button.dataset.paymentToggle);
      if (!target) return;
      const showing = target.classList.toggle('visible');
      target.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
      if (showing) target.querySelector('input[name="amount"]')?.focus({ preventScroll: true });
    });
  });

  // Lightweight SVG collection chart (no charting dependency or external requests).
  const chart = $('#collectionChart');
  if (chart) {
    const svg = $('.chart-svg', chart);
    let points = [];
    try { points = JSON.parse(chart.dataset.points || '[]'); } catch { points = []; }
    const NS = 'http://www.w3.org/2000/svg';
    const make = (tag, attrs = {}) => {
      const el = document.createElementNS(NS, tag);
      Object.entries(attrs).forEach(([key, value]) => el.setAttribute(key, String(value)));
      return el;
    };
    const width = 700;
    const height = 210;
    const padX = 16;
    const padTop = 14;
    const padBottom = 15;
    const innerHeight = height - padTop - padBottom;
    const safe = points.map((p) => ({ label: String(p.label || ''), value: Math.max(0, Number(p.value) || 0) }));
    const maxValue = Math.max(1, ...safe.map((p) => p.value));
    [0.25, 0.5, 0.75, 1].forEach((fraction) => {
      svg.appendChild(make('line', {
        x1: padX, x2: width - padX,
        y1: padTop + innerHeight * (1 - fraction),
        y2: padTop + innerHeight * (1 - fraction),
        stroke: '#edf1f5', 'stroke-width': 1, 'stroke-dasharray': '3 6'
      }));
    });
    if (safe.length && safe.some((p) => p.value > 0)) {
      const coords = safe.map((p, i) => ({
        x: padX + (safe.length === 1 ? (width - padX * 2) / 2 : i * (width - padX * 2) / (safe.length - 1)),
        y: padTop + innerHeight - (p.value / maxValue) * (innerHeight * 0.82) - innerHeight * 0.06,
        value: p.value,
      }));
      const linePath = coords.map((p, i) => `${i ? 'L' : 'M'} ${p.x} ${p.y}`).join(' ');
      const areaPath = `${linePath} L ${coords[coords.length - 1].x} ${height - padBottom} L ${coords[0].x} ${height - padBottom} Z`;
      const defs = make('defs');
      const gradient = make('linearGradient', { id: 'collectionAreaGradient', x1: '0', x2: '0', y1: '0', y2: '1' });
      gradient.appendChild(make('stop', { offset: '0%', 'stop-color': '#19b99a', 'stop-opacity': '.22' }));
      gradient.appendChild(make('stop', { offset: '100%', 'stop-color': '#19b99a', 'stop-opacity': '0' }));
      defs.appendChild(gradient);
      svg.appendChild(defs);
      svg.appendChild(make('path', { d: areaPath, fill: 'url(#collectionAreaGradient)' }));
      const line = make('path', { d: linePath, fill: 'none', stroke: '#16b795', 'stroke-width': 3, 'stroke-linecap': 'round', 'stroke-linejoin': 'round' });
      svg.appendChild(line);
      coords.forEach((p, i) => {
        if (i === coords.length - 1) svg.appendChild(make('circle', { cx: p.x, cy: p.y, r: 8, fill: 'rgba(22,183,149,.12)' }));
        svg.appendChild(make('circle', { cx: p.x, cy: p.y, r: i === coords.length - 1 ? 4 : 3, fill: '#fff', stroke: '#16b795', 'stroke-width': 2 }));
        const title = make('title');
        title.textContent = `${safe[i].label}: ₹${p.value.toLocaleString('en-IN')}`;
        svg.lastChild.appendChild(title);
      });
      line.style.strokeDasharray = '1200';
      line.style.strokeDashoffset = '1200';
      requestAnimationFrame(() => {
        line.style.transition = 'stroke-dashoffset 1.25s ease';
        line.style.strokeDashoffset = '0';
      });
    } else {
      const label = make('text', { x: width / 2, y: height / 2, 'text-anchor': 'middle', class: 'chart-empty' });
      label.textContent = 'Payment activity will appear here';
      svg.appendChild(label);
    }
  }

  // CSV upload feedback and drag/drop affordance.
  const fileInput = $('#csvFile');
  const dropzone = $('.upload-dropzone');
  const fileName = $('#uploadFileName');
  const showSelectedFile = (file) => {
    if (fileName && file) fileName.textContent = file.name;
  };
  fileInput?.addEventListener('change', () => showSelectedFile(fileInput.files?.[0]));
  if (dropzone && fileInput) {
    ['dragenter', 'dragover'].forEach((name) => dropzone.addEventListener(name, (event) => {
      event.preventDefault();
      dropzone.classList.add('dragover');
    }));
    ['dragleave', 'drop'].forEach((name) => dropzone.addEventListener(name, (event) => {
      event.preventDefault();
      dropzone.classList.remove('dragover');
    }));
    dropzone.addEventListener('drop', (event) => {
      const file = event.dataTransfer?.files?.[0];
      if (file && file.name.toLowerCase().endsWith('.csv')) {
        const transfer = new DataTransfer();
        transfer.items.add(file);
        fileInput.files = transfer.files;
        showSelectedFile(file);
      }
    });
  }
})();
