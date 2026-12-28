// Only the launcher runs during reading. Exercises load on first use.
const article = document.querySelector('#content .article-container');
const heading = article?.querySelector('h1');
if (heading) {
  const tables = [...article.querySelectorAll('.museum-table-scroll > table')].filter(table =>
    !table.closest('[data-museum-lab]') && table.tHead?.rows.length === 1 &&
    table.tHead.rows[0].cells.length >= 2 && !table.querySelector('[colspan],[rowspan]') &&
    [...table.tBodies].some(body => [...body.rows].some(row =>
      row.cells.length === table.tHead.rows[0].cells.length &&
      [...row.cells].filter(cell => cell.textContent.trim()).length >= 2)));
  const labs = [...article.querySelectorAll('section[data-museum-lab]')];
  const toolbar = document.createElement('div');
  toolbar.style.cssText = 'display:flex;align-items:center;gap:1em;flex-wrap:wrap;margin:0 0 1em;font:500 15px/2 var(--museum-sans-font);color:var(--museum-text-muted)';
  heading.after(toolbar);
  function launcher(label, table) {
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = label;
    button.setAttribute('aria-haspopup', 'dialog');
    button.style.cssText = 'color:var(--museum-accent);background:none;border:0;font:600 15px/2 var(--museum-sans-font);padding:0;cursor:pointer;text-decoration:underline;text-underline-offset:4px';
    button.onclick = async () => {
      if (button.hasAttribute('aria-busy')) return;
      button.setAttribute('aria-busy', 'true');
      button.textContent = '加载中…';
      try {
        const library = await import('./labs/library.js');
        await library.open(tables, table);
        button.textContent = label;
      } catch (error) {
        console.error(error);
        button.textContent = '加载失败，重试';
      } finally {
        button.removeAttribute('aria-busy');
      }
    };
    return button;
  }
  toolbar.append(launcher('打开实验室'));
  if (labs.length) {
    const jump = document.createElement('a');
    jump.href = '#' + labs[0].id;
    jump.textContent = '本篇 ' + labs.length + ' 个实验 ↓';
    toolbar.append(jump);
  }
  if (tables.length) toolbar.append(tables.length + ' 张表可自测');
  for (const table of tables) {
    const start = launcher('用这张表自测', table);
    start.style.fontSize = '14px';
    table.parentElement.after(start);
  }
}
