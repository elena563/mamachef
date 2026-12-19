from django.contrib import messages
from django.db.models import Count, Q

from kitchen.models import Ingredient, ShoppingListItem

from .ingredient_validation import get_ingredient_or_custom, validate_quantity_unit


def save_list_items(request, shop_list):
    names = request.POST.getlist("item")
    quantities = request.POST.getlist("quantity")
    units = request.POST.getlist("unit")
    has_errors = False

    for i, raw_name in enumerate(names):
        name = raw_name.strip().lower()
        quantity = quantities[i].strip() if i < len(quantities) else ""
        unit = units[i].strip() if i < len(units) else ""
        if not name:
            if quantity or unit:
                messages.error(request, f"Item name is required for item #{i + 1}")
                has_errors = True
            continue

        if not _save_list_item(request, shop_list, name, quantities[i], units[i], i):
            has_errors = True

    return not has_errors


def _save_list_item(request, shop_list, name, raw_quantity, unit, index):
    item, is_custom = get_ingredient_or_custom(name)
    quantity = raw_quantity.strip() if raw_quantity and raw_quantity.strip() else None
    is_valid = True
    if quantity:
        if not is_custom:
            is_valid, error = validate_quantity_unit(quantity, unit, item, for_list=True)
        if not is_valid:
            messages.error(request, error)

    bought = f"bought_{index}" in request.POST

    ShoppingListItem.objects.create(
        shopping_list=shop_list,
        ingredient=item if isinstance(item, Ingredient) else None,
        custom_name=item if isinstance(item, str) else "",
        quantity=quantity,
        unit=unit,
        bought=bought,
    )
    return is_valid


def filter_recipes(
    recipes,
    search_query=None,
    ingredients=None,
    difficulty=None,
    preparation_time=None,
    cooking_method=None,
    category=None,
):
    if search_query:
        recipes = recipes.filter(Q(name__icontains=search_query) | Q(description__icontains=search_query))

    if ingredients:
        ingredient_query = Q()
        for ingredient in ingredients:
            ingredient_query |= Q(ingredients__ingredient__name_en__icontains=ingredient) | Q(
                ingredients__ingredient__name_it__icontains=ingredient
            )
        recipes = (
            recipes.filter(ingredient_query)
            .annotate(num_ingredients=Count("ingredients__ingredient"))
            .order_by("-num_ingredients")
            .distinct()
        )

    if difficulty:
        recipes = recipes.filter(difficulty__in=difficulty)

    if cooking_method:
        recipes = recipes.filter(cooking_method__in=cooking_method)

    if category:
        recipes = recipes.filter(category__in=category)

    if preparation_time and preparation_time != "all":
        if preparation_time == "lt30":
            recipes = recipes.filter(preparation_time__lt=30)
        elif preparation_time == "30-60":
            recipes = recipes.filter(preparation_time__gte=30, preparation_time__lte=60)
        elif preparation_time == "gt60":
            recipes = recipes.filter(preparation_time__gt=60)

    return recipes
