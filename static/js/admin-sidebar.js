(function () {
  const toggle = document.getElementById('toggle-nav-sidebar');
  const overlay = document.querySelector('.admin-sidebar-overlay');
  const main = document.getElementById('main');

  if (!toggle || !overlay || !main) return;

  overlay.addEventListener('click', function () {
    if (main.classList.contains('shifted')) toggle.click();
  });

  document.addEventListener('keydown', function (event) {
    if (event.key === 'Escape' && main.classList.contains('shifted')) {
      toggle.click();
      toggle.focus();
    }
  });
})();
