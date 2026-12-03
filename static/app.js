// theme (cookie-backed so the server renders the right theme; CSP-safe, no inline scripts)
document.getElementById('theme-toggle').addEventListener('click', function () {
  var cur = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
  document.documentElement.setAttribute('data-theme', cur);
  localStorage.setItem('yn_theme', cur);
  document.cookie = 'yn_theme=' + cur + ';max-age=31536000;path=/;samesite=lax';
});
// bookmarks (guest mode, browser storage)
function getSaved() { try { return JSON.parse(localStorage.getItem('yn_saved') || '[]'); } catch (e) { return []; } }
function paintSaved() {
  var saved = getSaved();
  document.querySelectorAll('.bookmark-btn').forEach(function (b) {
    if (saved.indexOf(b.dataset.id) !== -1) b.classList.add('saved');
  });
}
document.querySelectorAll('.bookmark-btn').forEach(function (b) {
  b.addEventListener('click', function () {
    var saved = getSaved(), i = saved.indexOf(b.dataset.id);
    if (i === -1) { saved.push(b.dataset.id); b.classList.add('saved'); }
    else { saved.splice(i, 1); b.classList.remove('saved'); }
    localStorage.setItem('yn_saved', JSON.stringify(saved));
  });
});
paintSaved();
// share
document.querySelectorAll('.share-btn').forEach(function (b) {
  b.addEventListener('click', function () {
    var data = { title: b.dataset.title, url: b.dataset.url };
    if (navigator.share) navigator.share(data).catch(function () {});
    else { navigator.clipboard && navigator.clipboard.writeText(data.url); b.textContent = '✓'; }
  });
});

// source discovery: prefill the add form only; saving stays a deliberate user action
document.querySelectorAll('.discover-btn').forEach(function (b) {
  b.addEventListener('click', function () {
    var form = b.closest('form');
    form.querySelector('[name=name]').value = b.dataset.name;
    form.querySelector('[name=feed_url]').value = b.dataset.feed;
    form.querySelector('[name=website_url]').value = b.dataset.web;
    form.querySelector('[name=country]').value = b.dataset.country;
    form.querySelector('[name=category]').value = b.dataset.cat;
    form.querySelector('[name=language]').value = b.dataset.lang;
    form.querySelector('[name=show_excerpt]').checked = b.dataset.excerpt === '1';
    form.querySelector('[name=show_image]').checked = b.dataset.image === '1';
    form.querySelector('[name=usage_note]').value = b.dataset.note || '';
    form.scrollIntoView({ behavior: 'smooth' });
  });
});
// confirm dialogs for forms carrying data-confirm (CSP-safe, no inline handlers)
document.querySelectorAll('form[data-confirm]').forEach(function (f) {
  f.addEventListener('submit', function (e) { if (!window.confirm(f.dataset.confirm)) e.preventDefault(); });
});
