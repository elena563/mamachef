from django.contrib import admin
from modeltranslation.admin import TranslationAdmin

from .models import Ingredient, Recipe, RecipeIngredient, Step


class RecipeIngredientInline(admin.TabularInline):
    model = RecipeIngredient
    extra = 1
    autocomplete_fields = ("ingredient",)


@admin.register(Recipe)
class RecipeAdmin(TranslationAdmin):
    inlines = [RecipeIngredientInline]


@admin.register(Ingredient)
class IngredientAdmin(TranslationAdmin):
    list_display = ("id", "name_en", "name_it", "countable")
    search_fields = ("name_en", "name_it")


@admin.register(Step)
class StepAdmin(TranslationAdmin):
    pass
