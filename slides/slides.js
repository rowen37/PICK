(() => {
  const slides = [...document.querySelectorAll('.slide')];
  const total = slides.length;
  const deckShell = document.getElementById('deckShell');
  const deckStage = document.getElementById('deckStage');
  const prevBtn = document.getElementById('prevBtn');
  const nextBtn = document.getElementById('nextBtn');
  const counterEl = document.getElementById('slideCounter');
  const progressFill = document.getElementById('progressFill');
  const overviewBtn = document.getElementById('overviewBtn');
  const gridBtn = document.getElementById('gridBtn');
  const fullscreenBtn = document.getElementById('fullscreenBtn');
  const overviewModal = document.getElementById('overviewModal');
  const overviewBackdrop = document.getElementById('overviewBackdrop');
  const overviewClose = document.getElementById('overviewClose');
  const overviewGrid = document.getElementById('overviewGrid');

  let current = 0;

  function clampIndex(idx) {
    return Math.max(0, Math.min(total - 1, idx));
  }

  function parseHash() {
    const match = window.location.hash.match(/^#(\d+)$/);
    if (!match) return 0;
    return clampIndex(Number(match[1]) - 1);
  }

  function renderOverview() {
    overviewGrid.replaceChildren();
    slides.forEach((slide, idx) => {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'overview-card' + (idx === current ? ' is-current' : '');
      card.innerHTML =
        `<span class="overview-num">${String(idx + 1).padStart(2, '0')} / ${String(total).padStart(2, '0')}</span>` +
        `<span class="overview-title">${slide.dataset.title || `Slide ${idx + 1}`}</span>`;
      card.addEventListener('click', () => {
        goTo(idx);
        closeOverview();
      });
      overviewGrid.appendChild(card);
    });
  }

  function goTo(index, { syncHash = true } = {}) {
    current = clampIndex(index);
    slides.forEach((slide, idx) => {
      const active = idx === current;
      slide.classList.toggle('is-active', active);
      slide.setAttribute('aria-hidden', String(!active));
    });
    const num = String(current + 1).padStart(2, '0');
    const tot = String(total).padStart(2, '0');
    counterEl.textContent = `${num} / ${tot}`;
    progressFill.style.width = `${((current + 1) / total) * 100}%`;
    prevBtn.disabled = current === 0;
    nextBtn.disabled = current === total - 1;

    if (syncHash) {
      const targetHash = `#${current + 1}`;
      if (window.location.hash !== targetHash) {
        history.replaceState(null, '', targetHash);
      }
    }
  }

  function openOverview() {
    renderOverview();
    overviewModal.hidden = false;
    overviewBtn.setAttribute('aria-expanded', 'true');
    overviewClose.focus();
  }

  function closeOverview() {
    if (overviewModal.hidden) return;
    overviewModal.hidden = true;
    overviewBtn.setAttribute('aria-expanded', 'false');
    overviewBtn.focus();
  }

  function toggleFullscreen() {
    if (!document.fullscreenElement) {
      deckShell.requestFullscreen?.().catch(() => {});
    } else {
      document.exitFullscreen?.().catch(() => {});
    }
  }

  prevBtn.addEventListener('click', () => goTo(current - 1));
  nextBtn.addEventListener('click', () => goTo(current + 1));
  overviewBtn.addEventListener('click', openOverview);
  gridBtn.addEventListener('click', openOverview);
  overviewClose.addEventListener('click', closeOverview);
  overviewBackdrop.addEventListener('click', closeOverview);
  fullscreenBtn.addEventListener('click', toggleFullscreen);

  // Click on left/right side of stage to step through slides (ignoring interactive links/buttons)
  deckStage.addEventListener('click', (event) => {
    if (event.target.closest('a, button')) return;
    const rect = deckStage.getBoundingClientRect();
    const ratio = (event.clientX - rect.left) / rect.width;
    if (ratio < 0.25) {
      goTo(current - 1);
    } else if (ratio > 0.25) {
      goTo(current + 1);
    }
  });

  // Keyboard navigation
  document.addEventListener('keydown', (event) => {
    if (!overviewModal.hidden) {
      if (event.key === 'Escape') {
        event.preventDefault();
        closeOverview();
      }
      return;
    }
    if (event.metaKey || event.ctrlKey || event.altKey) return;

    switch (event.key) {
      case 'ArrowRight':
      case 'PageDown':
      case ' ':
        if (event.target.closest('a, button') && event.key === ' ') return;
        event.preventDefault();
        goTo(current + 1);
        break;
      case 'ArrowLeft':
      case 'PageUp':
        event.preventDefault();
        goTo(current - 1);
        break;
      case 'Home':
        event.preventDefault();
        goTo(0);
        break;
      case 'End':
        event.preventDefault();
        goTo(total - 1);
        break;
      case 'g':
      case 'G':
        event.preventDefault();
        openOverview();
        break;
      case 'f':
      case 'F':
        event.preventDefault();
        toggleFullscreen();
        break;
      default:
        break;
    }
  });

  // Touch swipe navigation
  let touchStartX = null;
  let touchStartY = null;
  deckStage.addEventListener('touchstart', (event) => {
    if (event.touches.length !== 1) return;
    touchStartX = event.touches[0].clientX;
    touchStartY = event.touches[0].clientY;
  }, { passive: true });

  deckStage.addEventListener('touchend', (event) => {
    if (touchStartX === null || event.changedTouches.length !== 1) return;
    const dx = event.changedTouches[0].clientX - touchStartX;
    const dy = event.changedTouches[0].clientY - touchStartY;
    touchStartX = null;
    touchStartY = null;
    if (Math.abs(dx) > 48 && Math.abs(dx) > Math.abs(dy) * 1.4) {
      goTo(dx < 0 ? current + 1 : current - 1);
    }
  }, { passive: true });

  window.addEventListener('hashchange', () => {
    goTo(parseHash(), { syncHash: false });
  });

  goTo(parseHash(), { syncHash: false });
})();
