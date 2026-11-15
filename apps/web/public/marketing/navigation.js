/** Navigation initializes independently of the cinematic scene. */
const header = document.getElementById('aurora-nav-header');
const toggle = document.getElementById('aurora-nav-toggle');
const links = document.getElementById('aurora-nav-links');

if (header instanceof HTMLElement && toggle instanceof HTMLButtonElement && links instanceof HTMLUListElement && getComputedStyle(header).position === 'fixed') {
  const mobile = matchMedia('(max-width: 900px)');
  const setOpen = (open         , restoreFocus = false) => {
    toggle.setAttribute('aria-expanded', String(open));
    toggle.setAttribute('aria-label', open ? 'Close navigation' : 'Open navigation');
    links.hidden = mobile.matches && !open;
    if (restoreFocus) toggle.focus();
  };

  const focusDestination = (target             ) => {
    const previousTabIndex = target.getAttribute('tabindex');
    target.setAttribute('tabindex', '-1');
    target.classList.add('aurora-nav-destination');
    target.focus({preventScroll: true});
    target.addEventListener('blur', () => {
      if (previousTabIndex === null) target.removeAttribute('tabindex');
      else target.setAttribute('tabindex', previousTabIndex);
      target.classList.remove('aurora-nav-destination');
    }, {once: true});
  };

  // The loader temporarily locks page height. Resolve incoming section links once it releases.
  if (location.hash) {
    const alignIncomingAnchor = () => {
      document.fonts.ready.then(() => requestAnimationFrame(() => {
        const target = document.getElementById(location.hash.slice(1));
        if (!target) return;
        target.scrollIntoView({block: 'start', behavior: 'instant'});
        focusDestination(target);
      }));
    };
    if (document.body.dataset.heroReady === 'true') alignIncomingAnchor();
    else {
      const observer = new MutationObserver(() => {
        if (document.body.dataset.heroReady !== 'true') return;
        observer.disconnect();
        alignIncomingAnchor();
      });
      observer.observe(document.body, {attributes: true, attributeFilter: ['data-hero-ready']});
    }
  }

  toggle.addEventListener('click', () => setOpen(toggle.getAttribute('aria-expanded') !== 'true'));
  header.addEventListener('keydown', event => {
    if (event.key === 'Escape') setOpen(false, true);
  });
  document.addEventListener('pointerdown', event => {
    if (event.target instanceof Node && !header.contains(event.target)) setOpen(false);
  });
  header.addEventListener('focusout', () => setTimeout(() => {
    if (!header.contains(document.activeElement)) setOpen(false);
  }, 0));
  links.addEventListener('click', event => {
    const link = event.target instanceof Element ? event.target.closest('a') : null;
    if (!(link instanceof HTMLAnchorElement)) return;
    setOpen(false);
    // Preserve native navigation and history, moving focus only for local anchors.
    if (link.pathname !== location.pathname || !link.hash) return;
    const target = document.getElementById(link.hash.slice(1));
    if (!target) return;
    focusDestination(target);
  });
  for (const link of links.querySelectorAll('a')) {
    if (link instanceof HTMLAnchorElement && link.pathname === location.pathname && !link.hash) {
      link.setAttribute('aria-current', 'page');
    }
  }
  mobile.addEventListener('change', () => setOpen(false));
  setOpen(false);
  header.hidden = false;
}

// Immediate visual transition when entering the Explorer
document.addEventListener('click', event => {
  const link = event.target instanceof Element ? event.target.closest('a[href="/explorer"], [data-product-entry]') : null;
  if (!link) return;
  const loader = document.getElementById('aurora-loader');
  if (loader) {
    loader.setAttribute('data-state', 'playing');
    loader.removeAttribute('aria-hidden');
    document.body.setAttribute('data-hero-ready', 'false');
  }
});
