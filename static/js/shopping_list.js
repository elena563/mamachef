document.body.addEventListener('htmx:responseError', (e) => {
  alert(e.detail.xhr.responseText);
});

document.addEventListener('DOMContentLoaded', () => {
  const items = document.querySelectorAll('.item-cont');

  items.forEach((item) => {
    const label = item.querySelector('.item-label');
    const view = item.querySelector('.view-mode');
    const edit = item.querySelector('.edit-mode');
    label.addEventListener('click', () => {
      view.classList.add('hidden');
      edit.classList.remove('hidden');
    });

    const checkbox = item.querySelector('.item-checkbox');
    checkbox.addEventListener('change', () => {
      item.classList.toggle('bought', checkbox.checked);
      label.classList.toggle('line-through', checkbox.checked);
    });
  });
});
