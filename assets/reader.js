(() => {
  document.querySelectorAll('nav a[href]').forEach(link => {
    const target = new URL(link.href, location.href);
    if (target.origin === location.origin && target.pathname === location.pathname) link.setAttribute('aria-current', 'page');
  });
  // Pull down at the top of the page to reload it; the masthead identity (mark and wordmark)
  // drains as the pull grows. It travels only a little, so it stays inside the sticky header
  // instead of crossing its border. An active search or topic filter would be lost by a
  // reload, so the gesture is off while one is set.
  window.PullLogoRefresh?.init({
    logo: '[data-plr-logo]',
    logoTravel: 0.1,
    logoScale: 0.1,
    fallbackLogo: { src: '/argus-mark.svg' },
    stretch: 'main',
    ignore: '.mobile-index ol',
    disabled: () => Boolean(document.querySelector('#story-search')?.value.trim() || document.querySelector('#story-topic')?.value),
    labels: { refreshing: document.querySelector('header')?.dataset.plrRefreshing },
  });
  const form = document.querySelector('.reader-tools');
  if (!form) return;
  const [of, stories, inIssue] = document.documentElement.lang === 'en' ? ['of', 'stories', 'In this issue'] : ['από', 'θέματα', 'Στο δελτίο'];
  const search = form.querySelector('#story-search');
  const topic = form.querySelector('#story-topic');
  const articles = [...document.querySelectorAll('.story-list article')];
  const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('el');
  const storyText = article => ['.meta', 'h2', '.summary'].map(selector => article.querySelector(selector)?.textContent || '').join(' ');
  const records = articles.map(article => ({ article, text: normalize(storyText(article)), topics: JSON.parse(article.dataset.topics || '[]') }));
  function filter() {
    const query = normalize(search.value.trim());
    let count = 0;
    for (const {article, text, topics} of records) {
      const visible = (!query || text.includes(query)) && (!topic.value || topics.includes(topic.value));
      article.hidden = !visible;
      document.querySelectorAll(`a[href="#${article.id}"]`).forEach(link => { link.closest('li').hidden = !visible; });
      if (visible) count++;
    }
    form.querySelector('#story-count').textContent = `${count} ${of} ${articles.length} ${stories}`;
    const indexCount = query || topic.value ? `${count} ${of} ${articles.length} ${stories}` : `${articles.length} ${stories}`;
    const indexLabel = document.querySelector('.mobile-index summary');
    if (indexLabel) indexLabel.textContent = `${inIssue} · ${indexCount}`;
    const desktopCount = document.querySelector('.desk-index > p');
    if (desktopCount) desktopCount.textContent = indexCount;
    document.querySelector('#no-stories').hidden = count > 0;
  }
  document.querySelector('.reset-story-filters')?.addEventListener('click', () => { form.reset(); search.focus(); });
  form.hidden = false;
  form.addEventListener('submit', event => event.preventDefault());
  form.addEventListener('input', filter);
  form.addEventListener('reset', () => { search.value = ''; topic.value = ''; filter(); });
  // Carry keyboard focus with the native fragment jump into the selected story.
  document.querySelectorAll('.desk-index a, .mobile-index a, .jump-stories, .foundation-skip-link').forEach(link => {
    link.addEventListener('click', event => {
      if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      const target = document.getElementById(link.hash.slice(1));
      if (!target || !(target.closest('.story-list') || ['stories', 'content'].includes(target.id))) return;
      const index = link.closest('.mobile-index');
      if (index) index.open = false;
      target.tabIndex = -1;
      target.focus({ preventScroll: true });
    });
  });
  filter();
})();
