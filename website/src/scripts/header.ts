const header = document.getElementById('site-header');
if (header && !header.classList.contains('solid')) {
  const onScroll = () => {
    header.classList.toggle('scrolled', window.scrollY > 12);
  };
  window.addEventListener('scroll', onScroll, { passive: true });
  onScroll();
}

const mobileMenu = document.getElementById('mobile-menu');
if (mobileMenu instanceof HTMLDetailsElement) {
  mobileMenu.querySelectorAll('a').forEach((link) => {
    link.addEventListener('click', () => {
      mobileMenu.open = false;
    });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && mobileMenu.open) {
      mobileMenu.open = false;
      mobileMenu.querySelector('summary')?.focus();
    }
  });
}
