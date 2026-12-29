// La sección que cruza el centro de la pantalla elige las palabras fijas; los ojos
// siguen el puntero y las fotos se abren en grande.
(() => {
  const root = document.querySelector('main.sk');
  if (!root) return;
  const shout = root.querySelector('.sk-shout');
  const say = root.querySelector('.sk-say');
  const pupils = root.querySelector('.sk-creature .pupils');
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;

  // the section crossing the middle of the screen picks the words
  if (shout && say) {
    const seen = new IntersectionObserver((entries) => {
      entries.forEach(({ isIntersecting, target }) => {
        if (!isIntersecting || shout.textContent === target.dataset.shout) return;
        shout.textContent = target.dataset.shout ?? '';
        say.textContent = target.dataset.say ?? '';
        shout.classList.remove('is-writing');
        void shout.offsetWidth;
        shout.classList.add('is-writing');
      });
    }, { rootMargin: '-50% 0px -49% 0px' });
    root.querySelectorAll('[data-shout]').forEach((s) => seen.observe(s));
  }

  const look = (x, y) => {
    if (still || !pupils || !pupils.ownerSVGElement) return;
    const box = pupils.ownerSVGElement.getBoundingClientRect();
    const dx = x - (box.left + box.width / 2);
    const dy = y - (box.top + box.height / 3);
    const d = Math.hypot(dx, dy) || 1;
    pupils.setAttribute('transform', `translate(${(dx / d) * 6} ${(dy / d) * 6})`);
  };
  addEventListener('pointermove', (e) => look(e.clientX, e.clientY), { passive: true });
  addEventListener('scroll', () => look(innerWidth / 2, ((scrollY / 6) % innerHeight)), { passive: true });

  const view = root.querySelector('.sk-view');
  const img = view ? view.querySelector('img') : null;
  const cap = view ? view.querySelector('figcaption') : null;
  if (view && img && cap) {
    const shots = [...root.querySelectorAll('.sk-shot button')];
    let at = 0;
    const show = (i) => {
      if (!shots.length) return;
      at = (i + shots.length) % shots.length;
      img.src = shots[at].dataset.full || '';
      const thumb = shots[at].querySelector('img');
      img.alt = thumb ? thumb.alt : '';
      cap.textContent = shots[at].dataset.meta || '';
    };
    shots.forEach((b, i) => b.addEventListener('click', () => { show(i); view.showModal(); }));
    view.addEventListener('click', (e) => {
      const step = e.target.closest('[data-step]');
      if (step) show(at + Number(step.dataset.step));
      else if (e.target === view || e.target.closest('[data-close]')) view.close();
    });
    view.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowLeft') show(at - 1);
      if (e.key === 'ArrowRight') show(at + 1);
    });
    let downX = null;
    img.addEventListener('pointerdown', (e) => { downX = e.clientX; });
    img.addEventListener('pointerup', (e) => {
      if (downX !== null && Math.abs(e.clientX - downX) > 40) show(at + (e.clientX < downX ? 1 : -1));
      downX = null;
    });
  }
})();
