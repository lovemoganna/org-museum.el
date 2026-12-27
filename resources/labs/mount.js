import {mount} from './general.js';
for (const el of document.querySelectorAll('section[data-museum-lab]')) {
  try {
    const lab = JSON.parse(el.dataset.museumLab);
    if (lab.v === 2) mount(el,lab);
  } catch (error) { console.error('保留原文中的静态示例',error); }
}
