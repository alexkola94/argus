(() => {
  const form = document.querySelector('.reader-tools');
  if (!form) return;
  const search = form.querySelector('#story-search');
  const topic = form.querySelector('#story-topic');
  const articles = [...document.querySelectorAll('.story-list article')];
  const normalize = value => value.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('el');
  const records = articles.map(article => ({ article, text: normalize(article.textContent), topics: JSON.parse(article.dataset.topics || '[]') }));
  function filter() {
    const query = normalize(search.value.trim());
    let count = 0;
    for (const {article, text, topics} of records) {
      const visible = (!query || text.includes(query)) && (!topic.value || topics.includes(topic.value));
      article.hidden = !visible;
      document.querySelectorAll(`a[href="#${article.id}"]`).forEach(link => { link.closest('li').hidden = !visible; });
      if (visible) count++;
    }
    form.querySelector('#story-count').textContent = `${count} από ${articles.length} θέματα`;
    document.querySelector('#no-stories').hidden = count > 0;
  }
  form.hidden = false;
  form.addEventListener('submit', event => event.preventDefault());
  form.addEventListener('input', filter);
  form.addEventListener('reset', () => { search.value = ''; topic.value = ''; filter(); });
  filter();
})();
