export function setupDynamicFields(addSelector, containerId, templateId, prefix = null) {
  const addBtn = document.querySelector(addSelector);
  const container = document.getElementById(containerId);
  const template = document.getElementById(templateId);

  if (!addBtn || !container || !template) return;

  addBtn.addEventListener('click', () => {
    const newEl = template.content.firstElementChild.cloneNode(true);
    if (prefix) {
      const totalForms = document.getElementById(`id_${prefix}-TOTAL_FORMS`);
      if (totalForms) {
        const index = Number.parseInt(totalForms.value, 10);
        newEl.innerHTML = newEl.innerHTML.replace(/__prefix__/g, index);
        totalForms.value = index + 1;
      }
    }
    container.appendChild(newEl);
    if (templateId === 'ingredient-template') {
      setupIngredientSuggestions(
        newEl.querySelector('input[name$="-ingredient_name"], input[name="ingredient"]')
      );
    }
  });

  container.addEventListener('click', (e) => {
    const removeBtn = e.target.closest('.remove_btn, .remove_parent_btn');
    if (!removeBtn) return;

    let row;
    if (removeBtn.classList.contains('remove_parent_btn')) {
      row = removeBtn.parentElement.parentElement; // shopping-list
    } else {
      row = removeBtn.closest('.ingredient-row, .step-wrapper') || removeBtn.parentElement; // recipe
    }
    if (!row) return;

    const deleteInput = row.querySelector('input[name$="-DELETE"]');
    if (deleteInput) {
      deleteInput.checked = true;
      row.classList.add('hidden');
    } else {
      row.remove();
    }
  });
}

function swapSteps(step1, step2) {
  const temp = document.createElement('div');
  step1.parentNode.insertBefore(temp, step1);
  step2.parentNode.insertBefore(step1, step2);
  temp.parentNode.insertBefore(step2, temp);
  temp.remove();
}

function previousStep(step) {
  let element = step.previousElementSibling;
  while (element && (!element.classList.contains('step-wrapper') || element.classList.contains('hidden'))) {
    element = element.previousElementSibling;
  }
  return element;
}

function nextStep(step) {
  let element = step.nextElementSibling;
  while (element && (!element.classList.contains('step-wrapper') || element.classList.contains('hidden'))) {
    element = element.nextElementSibling;
  }
  return element;
}

function initializeForm() {
  setupDynamicFields('.add-ingredient-btn', 'ingredients-container', 'ingredient-template', 'ingredients');
  setupDynamicFields('.add-step-btn', 'steps-container', 'step-template', 'steps');

  const form = document.getElementById('recipe-form') || document.querySelector('form');
  if (form) {
    form.addEventListener('submit', () => {
      // Refresh used ingredient names and step order from the current DOM.
      document.querySelectorAll('#steps-container > .step-wrapper').forEach((div, index) => {
        if (div.classList.contains('hidden')) return;

        const descriptionInput = div.querySelector('textarea');
        const idInput = div.querySelector('input[name$="-id"]');
        const isExisting = idInput && idInput.value;
        const hasDescription = descriptionInput && descriptionInput.value.trim();
        if (!isExisting && !hasDescription) return;

        const hiddenInput = div.querySelector('input[name$="-used_ingredient_names"]');
        const checkedBoxes = div.querySelectorAll('.step-ingredient-checkbox:checked');
        const ingredients = Array.from(checkedBoxes)
          .map((cb) => cb.value)
          .filter((v) => v);
        if (hiddenInput) {
          hiddenInput.value = ingredients.join(',');
        }
        const orderInput = div.querySelector('input[name$="-order"]');
        if (orderInput) {
          orderInput.value = index + 1;
        }
      });
    });
  }

  const recipeForm = document.getElementById('recipe-form');
  if (recipeForm) {
    recipeForm.addEventListener('submit', () => {
      const loading = document.getElementById('recipe-loading');
      if (loading) {
        loading.classList.remove('hidden');
      }
      const submitBtn = recipeForm.querySelector('button[type="submit"]');
      if (submitBtn) {
        submitBtn.disabled = true;
      }
    });
  }

  // Handle step reordering (up/down buttons)
  document.addEventListener('click', (e) => {
    if (e.target.classList.contains('up_btn')) {
      const stepWrapper = e.target.closest('.step-wrapper');
      const previous = stepWrapper && previousStep(stepWrapper);
      if (previous) swapSteps(stepWrapper, previous);
    } else if (e.target.classList.contains('down_btn')) {
      const stepWrapper = e.target.closest('.step-wrapper');
      const next = stepWrapper && nextStep(stepWrapper);
      if (next) swapSteps(stepWrapper, next);
    }
  });

  document.addEventListener('change', (e) => {
    const checkbox = e.target;

    if (checkbox.type === 'checkbox' && checkbox.classList.contains('step-ingredient-checkbox')) {
      const stepWrapper = checkbox.closest('.step-wrapper');
      if (!stepWrapper) return;

      const hiddenInput = stepWrapper.querySelector('input[name$="-used_ingredient_names"]');
      if (!hiddenInput) return;

      const checkedBoxes = stepWrapper.querySelectorAll('.step-ingredient-checkbox:checked');
      const ingredients = Array.from(checkedBoxes)
        .map((cb) => cb.value)
        .filter((v) => v);

      hiddenInput.value = ingredients.join(',');
    }
  });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', initializeForm);
} else {
  initializeForm();
}

function setupIngredientSuggestions(inputElement) {
  if (!inputElement) return;

  let timeout = null;
  let suggestionsDiv = null;

  inputElement.addEventListener('input', function (e) {
    const query = e.target.value.trim();

    if (suggestionsDiv) {
      suggestionsDiv.remove();
    }

    if (query.length < 1) return;

    // Debounce: wait 300ms
    clearTimeout(timeout);
    timeout = setTimeout(() => {
      fetch(`/api/ingredients/autocomplete/?q=${encodeURIComponent(query)}`)
        .then((response) => response.json())
        .then((data) => {
          const queryLower = query.toLowerCase();
          if (data.ingredients.length > 0 && !data.ingredients.some((s) => s.toLowerCase() === queryLower)) {
            showSuggestions(inputElement, data.ingredients);
          }
        });
    }, 300);
  });

  function showSuggestions(input, suggestions) {
    suggestionsDiv = document.createElement('div');
    suggestionsDiv.className =
      'bg-base-50 border-2 border-light-blue rounded-md shadow-lg fixed z-50 max-h-48 overflow-y-auto';

    const rect = input.getBoundingClientRect();
    suggestionsDiv.style.top = `${rect.bottom + 2}px`;
    suggestionsDiv.style.left = `${rect.left}px`;
    suggestionsDiv.style.width = `${rect.width}px`;

    suggestions.forEach((ingredient) => {
      const item = document.createElement('div');
      item.className = 'px-4 py-2 bg-white rounded-sm hover:bg-blue-100 cursor-pointer z-50';
      item.textContent = ingredient;

      item.addEventListener('click', () => {
        input.value = ingredient;
        suggestionsDiv.remove();
      });

      suggestionsDiv.appendChild(item);
    });

    document.body.appendChild(suggestionsDiv);
  }

  // remove when clicking outside
  document.addEventListener('mousedown', (e) => {
    if (suggestionsDiv && !inputElement.contains(e.target) && !suggestionsDiv.contains(e.target)) {
      suggestionsDiv.remove();
    }
  });

  window.addEventListener(
    'scroll',
    (e) => {
      if (suggestionsDiv && !suggestionsDiv.contains(e.target)) {
        suggestionsDiv.remove();
      }
    },
    true
  );
}

document.querySelectorAll('input[name="ingredient"], input[name$="-ingredient_name"]').forEach((input) => {
  setupIngredientSuggestions(input);
});
