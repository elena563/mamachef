import json

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import F
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from django.views.generic.edit import CreateView, UpdateView

from functions.language_helpers import detect_input_language, translate_batch
from functions.pdf import generate_list_pdf
from functions.recipe_helpers import (
    filter_recipes,
    get_ingredient_or_custom,
    save_list_items,
    validate_quantity_unit,
)

from .forms import (
    INGREDIENT_PREFIX,
    STEP_PREFIX,
    RecipeForm,
    RecipeIngredientFormSet,
    StepFormSet,
    UserForm,
    UserProfileForm,
)
from .models import (
    Ingredient,
    Recipe,
    RecipeIngredient,
    ShoppingList,
    ShoppingListItem,
    UserProfile,
)
from .variables import (
    COOKING_METHOD_CHOICES,
    DIFFICULTY_CHOICES,
    RECIPE_CATEGORY_CHOICES,
    UNIT_CHOICES,
    UNIT_LIST_CHOICES,
)

difficulty_levels = [{"value": "all", "label": _("All difficulties")}] + [
    {"value": value, "label": label} for value, label in DIFFICULTY_CHOICES
]
cooking_method_choices = [{"value": "all", "label": _("All cooking methods")}] + [
    {"value": value, "label": label} for value, label in COOKING_METHOD_CHOICES
]
category_choices = [{"value": "all", "label": _("All categories")}] + [
    {"value": value, "label": label} for value, label in RECIPE_CATEGORY_CHOICES
]
preparation_time_ranges = [
    {"value": "all", "label": _("All preparation times")},
    {"value": "lt30", "label": _("Less than 30 minutes")},
    {"value": "30-60", "label": _("30-60 minutes")},
    {"value": "gt60", "label": _("More than 60 minutes")},
]

# pages


def favorite_ids_for(user):
    if not user.is_authenticated:
        return set()
    profile, _ = UserProfile.objects.get_or_create(user=user)
    return set(profile.favorite_recipes.values_list("pk", flat=True))


def home(request):
    recipes = Recipe.objects.all().order_by("-created_at")[:6]
    meat_recipes = Recipe.objects.filter(category="Meat")[:3]
    pasta_recipes = Recipe.objects.filter(category="Pasta")[:3]
    dessert_recipes = Recipe.objects.filter(category="Dessert")[:3]
    return render(
        request,
        "home.html",
        {
            "recipes": recipes,
            "meat_recipes": meat_recipes,
            "pasta_recipes": pasta_recipes,
            "dessert_recipes": dessert_recipes,
            "favorite_ids": favorite_ids_for(request.user),
        },
    )


def recipes(request):
    """Recipes page view with search functionality"""
    recipes = Recipe.objects.all().order_by("-created_at")

    search_query = request.GET.get("q", "").strip()
    ingredients = [i.strip() for i in request.GET.getlist("ingredients") if i.strip()]
    preparation_time = request.GET.get("preparation_time")
    difficulty = [d for d in request.GET.getlist("difficulty") if d and d != "all"]
    cooking_method = [c for c in request.GET.getlist("cooking_method") if c and c != "all"]
    category = [c for c in request.GET.getlist("category") if c and c != "all"]

    recipes = filter_recipes(
        recipes,
        search_query,
        ingredients,
        difficulty,
        preparation_time,
        cooking_method,
        category,
    )

    return render(
        request,
        "recipes.html",
        {
            "recipes": recipes,
            "ingredients": ingredients,
            "search_query": search_query,
            "difficulty_levels": difficulty_levels,
            "cooking_method_choices": cooking_method_choices,
            "preparation_time_ranges": preparation_time_ranges,
            "category_choices": category_choices,
            "selected_difficulty": request.GET.get("difficulty", "all"),
            "selected_cooking_method": request.GET.get("cooking_method", "all"),
            "selected_preparation_time": request.GET.get("preparation_time", "all"),
            "selected_category": request.GET.get("category", "all"),
            "favorite_ids": favorite_ids_for(request.user),
        },
    )


def recipe_detail(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    ingredients = RecipeIngredient.objects.filter(recipe=recipe)
    steps = recipe.steps.all()
    return render(
        request,
        "recipe_detail.html",
        {"recipe": recipe, "ingredients": ingredients, "steps": steps},
    )


def guided_mode(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    steps = recipe.steps.all()
    return render(request, "guided_mode.html", {"recipe": recipe, "steps": steps})


@login_required
def profile(request):
    user = request.user
    profile_obj, _ = UserProfile.objects.get_or_create(user=user)
    recipes = Recipe.objects.filter(author=user)

    if request.method == "POST":
        uform = UserForm(request.POST, instance=user)
        pform = UserProfileForm(request.POST, request.FILES, instance=profile_obj)
        if uform.is_valid() and pform.is_valid():
            uform.save()
            pform.save()
            messages.success(request, "Profile updated successfully.")
            return redirect("Kitchen:profile")
        else:
            messages.error(request, "There were errors saving your profile.")
    else:
        uform = UserForm(instance=user)
        pform = UserProfileForm(instance=profile_obj)

    return render(
        request,
        "profile.html",
        {
            "recipes": recipes,
            "uform": uform,
            "pform": pform,
            "profile": profile_obj,
            "favorite_ids": set(profile_obj.favorite_recipes.values_list("pk", flat=True)),
        },
    )


# CRUD


def register(request):
    if request.method == "POST":
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            UserProfile.objects.create(user=user)
            ShoppingList.objects.create(user=user)
            login(request, user)
            return redirect("Kitchen:home")
    else:
        form = UserCreationForm()
    return render(request, "register.html", {"form": form})


ORDER_OFFSET = 100000


class RecipeFormView(LoginRequiredMixin):
    model = Recipe
    form_class = RecipeForm
    template_name = "recipe_form.html"

    def form_invalid(self, form):
        for field, errors in form.errors.items():
            if field == "__all__":
                continue
            field_label = form.fields[field].label or field.replace("_", " ").title()
            for error in errors:
                messages.error(self.request, f"{field_label}: {error}")
        for error in form.non_field_errors():
            messages.error(self.request, error)
        return super().form_invalid(form)

    def _add_formset_errors(self, label, formset):
        for form in formset.forms:
            for field, errors in form.errors.items():
                if field == "__all__":
                    field_label = label
                else:
                    field_name = form.fields[field].label or field.replace("_", " ").title()
                    field_label = f"{label} {field_name}"
                for error in errors:
                    messages.error(self.request, f"{field_label}: {error}")
        for error in formset.non_form_errors():
            messages.error(self.request, f"{label}: {error}")

    def get_success_url(self):
        return reverse_lazy("Kitchen:recipe_detail", kwargs={"pk": self.object.pk})  # NOSONAR

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["unit_choices"] = [choice[0] for choice in UNIT_CHOICES]
        instance = getattr(self, "object", None)
        lang = self.detect_recipe_language()[0] if self.request.method == "POST" else None

        if self.request.method == "POST":
            ingredient_formset = getattr(self, "ingredient_formset", None)
            step_formset = getattr(self, "step_formset", None)
            if ingredient_formset is None:
                ingredient_formset = RecipeIngredientFormSet(
                    self.request.POST,
                    instance=instance,
                    prefix=INGREDIENT_PREFIX,
                    form_kwargs={"lang": lang},
                )
            if step_formset is None:
                step_formset = StepFormSet(
                    self.request.POST,
                    instance=instance,
                    prefix=STEP_PREFIX,
                )
            context["ingredient_formset"] = ingredient_formset
            context["step_formset"] = step_formset
        else:
            context["ingredient_formset"] = RecipeIngredientFormSet(
                instance=instance,
                prefix=INGREDIENT_PREFIX,
                form_kwargs={"lang": lang},
            )
            context["step_formset"] = StepFormSet(
                instance=instance,
                prefix=STEP_PREFIX,
            )

        if instance and instance.pk:
            context["recipe_ingredients"] = instance.ingredients.select_related("ingredient")
        else:
            context["recipe_ingredients"] = []

        if instance and instance.image_asset:
            context["image_asset_url"] = instance.image_asset.url
        elif instance and instance.image_url:
            context["image_asset_url"] = instance.image_url
        else:
            context["image_asset_url"] = ""

        return context

    def detect_recipe_language(self):
        texts = [
            self.request.POST.get("name", ""),
            self.request.POST.get("description", ""),
            self.request.POST.get("notes", ""),
        ]
        for key, value in self.request.POST.items():
            if key.startswith(f"{STEP_PREFIX}-") and key.endswith("-description"):
                texts.append(value)
        return detect_input_language(texts)

    def apply_recipe_translations(self, obj, form, lang, changed):
        source, target = ("it", "en") if lang == "it" else ("en", "it")
        fields = {
            "name": form.cleaned_data.get("name", ""),
            "description": form.cleaned_data.get("description") or "",
            "notes": form.cleaned_data.get("notes") or "",
        }
        if "name" in changed:
            fields["name"] = fields["name"][:1].upper() + fields["name"][1:]
        if "description" in changed:
            fields["description"] = fields["description"][:1].upper() + fields["description"][1:]

        changed_fields = [field for field in ("name", "description", "notes") if field in changed]
        translate_fields = [field for field in changed_fields if fields[field]]
        translations = (
            iter(translate_batch([fields[field] for field in translate_fields], source, target))
            if translate_fields
            else iter(())
        )

        for field in changed_fields:
            value = fields[field]
            if not value:
                setattr(obj, f"{field}_{lang}", "")
                setattr(obj, f"{field}_{target}", "")
                continue
            translated = next(translations)
            if field == "name":
                translated = translated[:1].upper() + translated[1:]
            setattr(obj, f"{field}_{lang}", value)
            setattr(obj, f"{field}_{target}", translated)

    def _build_formsets(self, lang):
        instance = getattr(self, "object", None)
        if instance is not None and not instance.pk:
            instance = None
        ingredient_formset = RecipeIngredientFormSet(
            self.request.POST,
            instance=instance,
            prefix=INGREDIENT_PREFIX,
            form_kwargs={"lang": lang},
        )
        step_formset = StepFormSet(
            self.request.POST,
            instance=instance,
            prefix=STEP_PREFIX,
        )
        return ingredient_formset, step_formset

    def _save_step_usage(self, step_formset):
        ingredients_by_name = {
            recipe_ingredient.ingredient.name.lower(): recipe_ingredient.ingredient
            for recipe_ingredient in self.object.ingredients.select_related("ingredient")
        }
        for step_form in step_formset.forms:
            if not step_form.cleaned_data or step_form.cleaned_data.get("DELETE"):
                continue
            if not step_form.instance.pk:
                continue
            names = (step_form.cleaned_data.get("used_ingredient_names") or "").split(",")
            used = [
                ingredients_by_name[name.strip().lower()]
                for name in names
                if name.strip().lower() in ingredients_by_name
            ]
            step_form.instance.used_ingredients.set(used)

    def _reorder_steps(self, step_formset):
        ordered = [
            (int(step_form.cleaned_data.get("order") or 0), step_form.instance)
            for step_form in step_formset.forms
            if step_form.cleaned_data and not step_form.cleaned_data.get("DELETE") and step_form.instance.pk
        ]
        ordered.sort(key=lambda item: item[0])
        ordered_steps = [step for _, step in ordered]
        self.object.steps.update(order=F("order") + ORDER_OFFSET)
        for index, step in enumerate(ordered_steps, start=1):
            step.order = index
            step.save(update_fields=["order"])

    def _translate_steps(self, step_formset, lang):
        source, target = ("it", "en") if lang == "it" else ("en", "it")
        forms = [
            step_form
            for step_form in step_formset.forms
            if step_form.cleaned_data
            and not step_form.cleaned_data.get("DELETE")
            and step_form.instance.pk
            and "description" in step_form.changed_data
            and step_form.cleaned_data.get("description")
        ]
        if not forms:
            return

        translations = translate_batch(
            [step_form.cleaned_data["description"] for step_form in forms],
            source,
            target,
        )
        for step_form, translated in zip(forms, translations):
            description = step_form.cleaned_data["description"]
            setattr(step_form.instance, f"description_{lang}", description)
            setattr(step_form.instance, f"description_{target}", translated)
            step_form.instance.save(update_fields=[f"description_{lang}", f"description_{target}"])

    def form_valid(self, form):
        lang, error = self.detect_recipe_language()
        if error:
            messages.error(self.request, error)
            return self.form_invalid(form)

        ingredient_formset, step_formset = self._build_formsets(lang)
        self.ingredient_formset = ingredient_formset
        self.step_formset = step_formset
        ingredients_valid = ingredient_formset.is_valid()
        steps_valid = step_formset.is_valid()
        if not ingredients_valid or not steps_valid:
            self._add_formset_errors("Ingredient", ingredient_formset)
            self._add_formset_errors("Step", step_formset)
            return self.form_invalid(form)

        with transaction.atomic():
            if not form.instance.pk:
                form.instance.author = self.request.user
            self.object = form.save()
            self.object.steps.update(order=F("order") + ORDER_OFFSET)
            ingredient_formset.instance = self.object
            ingredient_formset.save()
            step_formset.instance = self.object
            step_formset.save()
            self._save_step_usage(step_formset)
            self._reorder_steps(step_formset)
            self._translate_steps(step_formset, lang)
            self.apply_recipe_translations(self.object, form, lang, set(form.changed_data))
            self.object.save()

        return redirect(self.get_success_url())


class RecipeCreateView(RecipeFormView, CreateView):
    pass


class RecipeUpdateView(RecipeFormView, UpdateView):
    def dispatch(self, request, *args, **kwargs):
        self.object = self.get_object()
        if self.object.author != request.user:
            messages.error(request, "You do not have permission to edit this recipe.")
            return redirect("Kitchen:recipe_detail", pk=self.object.pk)  # NOSONAR
        return super().dispatch(request, *args, **kwargs)


def ingredient_autocomplete(request):
    query = request.GET.get("q", "").strip().lower()

    if len(query) < 1:
        return JsonResponse({"ingredients": []})

    ingredients = Ingredient.objects.filter(name__istartswith=query).values_list("name", flat=True)[:10]

    return JsonResponse({"ingredients": list(ingredients)})


@login_required
@require_POST
def recipe_delete(request, pk):
    recipe = get_object_or_404(Recipe, pk=pk)
    if recipe.author != request.user:
        messages.error(request, "You do not have permission to delete this recipe.")
        return redirect("Kitchen:recipe_detail", pk=pk)  # NOSONAR
    recipe.delete()
    return redirect("Kitchen:recipes")


@login_required
@require_POST
def toggle_favorites(request, pk):
    user_profile, _ = UserProfile.objects.get_or_create(user=request.user)
    recipe = get_object_or_404(Recipe, pk=pk)
    if user_profile.favorite_recipes.filter(pk=recipe.pk).exists():
        user_profile.favorite_recipes.remove(recipe)
        favorited = False
    else:
        user_profile.favorite_recipes.add(recipe)
        favorited = True
    response = HttpResponse(status=200)
    response["HX-Trigger"] = json.dumps(
        {
            "favorite-toggled": {"id": recipe.pk, "favorited": favorited},
        }
    )
    return response


@login_required
def shopping_list(request):
    shop_list, _ = ShoppingList.objects.get_or_create(user=request.user)

    if request.method == "POST":
        list_name = request.POST.get("list_name", "").strip()
        if list_name:
            shop_list.name = list_name
            shop_list.save()

        with transaction.atomic():
            ShoppingListItem.objects.filter(shopping_list=shop_list).delete()
            save_list_items(request, shop_list)

        return redirect("Kitchen:shopping_list")

    bought_items = shop_list.items.filter(bought=True)
    return render(
        request,
        "shopping_list.html",
        {
            "shopping_list": shop_list,
            "unit_choices": [choice[0] for choice in UNIT_LIST_CHOICES],
            "bought_items": bought_items,
        },
    )


@login_required
@require_POST
def add_to_list(request):
    shopping_list = get_object_or_404(ShoppingList, user=request.user)
    ingredient_ids = request.POST.getlist("ingredient")

    for qi_id in ingredient_ids:
        try:
            recipe_ing = RecipeIngredient.objects.get(id=qi_id)
        except RecipeIngredient.DoesNotExist:
            continue
        ingredient = recipe_ing.ingredient
        quantity = recipe_ing.quantity
        unit = recipe_ing.unit
        item = ShoppingListItem.objects.filter(shopping_list=shopping_list, ingredient=ingredient).first()

        if item is None:
            ShoppingListItem.objects.create(
                shopping_list=shopping_list,
                ingredient=ingredient,
                quantity=quantity,
                unit=unit,
            )
        elif quantity is not None:
            item.quantity = (item.quantity or 0) + quantity
            item.save(update_fields=["quantity"])

        # TODO: check on units, conversion

    referer = request.META.get("HTTP_REFERER")
    if referer and url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}):
        return redirect(referer)
    return redirect("Kitchen:recipes")


@login_required
def export_pdf(request):
    shop_list, _ = ShoppingList.objects.get_or_create(user=request.user)
    pdf = generate_list_pdf(shop_list)
    return FileResponse(pdf, as_attachment=True, filename=f"{shop_list.name}.pdf")


@require_POST
@login_required
def toggle_item_bought(request, item_id):
    item = get_object_or_404(ShoppingListItem, id=item_id, shopping_list__user=request.user)
    item.bought = request.POST.get("bought") == "true"
    item.save(update_fields=["bought"])
    return HttpResponse(status=204)


def parse_quantity(raw):
    raw = (raw or "").strip().replace(",", ".")
    return float(raw) if raw else None  # ValueError if not a number


def _build_item_fields(post):
    name = post.get("item", "").strip().lower()
    if not name:
        return None, "Item name is required"

    raw_quantity = post.get("quantity", "").strip()
    try:
        quantity = parse_quantity(raw_quantity)
    except ValueError:
        return None, "Invalid quantity"

    unit = post.get("unit", "")
    found, is_custom = get_ingredient_or_custom(name)
    if raw_quantity and not is_custom:
        is_valid, error = validate_quantity_unit(raw_quantity.replace(",", "."), unit, found, for_list=True)
        if not is_valid:
            return None, error

    return {
        "ingredient": None if is_custom else found,
        "custom_name": found if is_custom else "",
        "quantity": quantity,
        "unit": unit,
    }, None


@login_required
@require_POST
def update_shopping_item(request, item_id):
    item = get_object_or_404(ShoppingListItem, id=item_id, shopping_list__user=request.user)

    fields, error = _build_item_fields(request.POST)
    if error:
        return HttpResponse(error, status=422)
    for field, value in fields.items():
        setattr(item, field, value)

    try:
        item.full_clean()
    except ValidationError as e:
        return HttpResponse("; ".join(e.messages), status=422)
    item.save()
    return HttpResponse(status=204)


@login_required
@require_POST
def add_shopping_item(request):
    shop_list, _ = ShoppingList.objects.get_or_create(user=request.user)
    fields, error = _build_item_fields(request.POST)
    if error:
        return HttpResponse(error, status=422)

    item = ShoppingListItem(shopping_list=shop_list, **fields)
    try:
        item.full_clean(exclude=["shopping_list"])
    except ValidationError as e:
        return HttpResponse("; ".join(e.messages), status=422)
    item.save()
    return HttpResponse(headers={"HX-Refresh": "true"})


@login_required
@require_POST
def delete_shopping_item(request, item_id):
    item = get_object_or_404(ShoppingListItem, id=item_id, shopping_list__user=request.user)
    item.delete()
    return HttpResponse()


@login_required
@require_POST
def delete_bought_items(request):
    ShoppingListItem.objects.filter(shopping_list__user=request.user, bought=True).delete()
    return HttpResponse(headers={"HX-Refresh": "true"})


@login_required
@require_POST
def clear_shopping_list(request):
    ShoppingListItem.objects.filter(shopping_list__user=request.user).delete()
    return HttpResponse(headers={"HX-Refresh": "true"})


@login_required
@require_POST
def rename_shopping_list(request):
    shop_list, _ = ShoppingList.objects.get_or_create(user=request.user)
    name = request.POST.get("list_name", "").strip()
    if not name:
        return HttpResponse("List name is required", status=422)

    shop_list.name = name
    try:
        shop_list.full_clean()
    except ValidationError as e:
        return HttpResponse("; ".join(e.messages), status=422)
    shop_list.save(update_fields=["name"])
    return HttpResponse(status=204)
