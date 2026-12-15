document.addEventListener('favorite-toggled', (event) => {
  const { id, favorited } = event.detail;
  setFavoritesState(id, favorited);
  syncFavoritesGrid(id, favorited);
});

function setFavoritesState(recipeId, favorited) {
  document.querySelectorAll(`[data-favorite-card][data-recipe-id="${recipeId}"]`).forEach((card) => {
    const icon = card.querySelector('[data-favorite-icon]');
    if (icon) icon.setAttribute('fill', favorited ? 'currentColor' : 'none');
  });
}

function syncFavoritesGrid(recipeId, favorited) {
  const grid = document.getElementById('favorites-grid');
  if (!grid) return;

  const empty = document.getElementById('favorites-empty');
  const existing = grid.querySelector(`[data-favorite-card][data-recipe-id="${recipeId}"]`);

  if (favorited) {
    if (!existing) {
      const source = document.querySelector(`[data-favorite-card][data-recipe-id="${recipeId}"]`);
      if (source) {
        const clone = source.cloneNode(true);
        grid.appendChild(clone);
        htmx.process(clone);
      }
    }
  } else if (existing) {
    existing.remove();
  }

  const hasCards = grid.querySelectorAll('[data-favorite-card]').length > 0;
  grid.classList.toggle('hidden', !hasCards);
  if (empty) empty.classList.toggle('hidden', hasCards);
}
