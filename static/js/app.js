(function () {
  const body = document.body;
  const toggle = document.getElementById('theme-toggle');
  const savedTheme = localStorage.getItem('ipl-theme');
  if (savedTheme === 'dark') body.classList.add('dark-mode');
  if (toggle) {
    toggle.textContent = body.classList.contains('dark-mode') ? '☀' : '◐';
    toggle.addEventListener('click', function () {
      body.classList.toggle('dark-mode');
      const dark = body.classList.contains('dark-mode');
      localStorage.setItem('ipl-theme', dark ? 'dark' : 'light');
      toggle.textContent = dark ? '☀' : '◐';
      window.dispatchEvent(new CustomEvent('ipl-theme-change', { detail: { dark: dark } }));
    });
  }
})();
