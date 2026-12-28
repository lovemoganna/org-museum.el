const heading = document.querySelector('#content .article-container h1');
if (heading) {
  const button = document.createElement('button');
  button.type = 'button';
  button.textContent = '打开实验室';
  button.setAttribute('aria-haspopup', 'dialog');
  button.style.cssText = 'color:var(--museum-accent);background:var(--museum-surface-muted);border:1px solid var(--museum-border-soft);border-radius:6px;font:600 15px/2 var(--museum-sans-font);padding:0 14px;cursor:pointer;margin:0 0 1em';
  heading.after(button);
  button.onclick = async () => {
    if (button.hasAttribute('aria-busy')) return;
    button.setAttribute('aria-busy', 'true');
    button.textContent = '加载实验…';
    try {
      const library = await import('./labs/library.js');
      await library.open();
      button.textContent = '打开实验室';
    } catch (error) {
      console.error(error);
      button.textContent = '加载失败，重试';
    } finally {
      button.removeAttribute('aria-busy');
    }
  };
}
