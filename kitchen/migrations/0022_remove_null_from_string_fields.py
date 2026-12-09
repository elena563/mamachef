import django.core.validators
from django.db import migrations, models

import kitchen.models


def validate_shopping_items(apps, schema_editor):
    shopping_item = apps.get_model("kitchen", "ShoppingListItem")
    if shopping_item.objects.filter(ingredient__isnull=True, custom_name__isnull=True).exists():
        raise RuntimeError(
            "Cannot enforce ingredient_or_custom_name: some shopping list items have "
            "no ingredient and no custom name. Fix those rows and run the migration again."
        )


def convert_nulls_to_empty(apps, schema_editor):
    fields_by_model = {
        "UserProfile": ("bio",),
        "Recipe": ("description", "notes", "cooking_method", "image_url"),
        "RecipeIngredient": ("unit",),
        "ShoppingListItem": ("custom_name", "unit"),
    }
    for model_name, fields in fields_by_model.items():
        model = apps.get_model("kitchen", model_name)
        for field in fields:
            model.objects.filter(**{f"{field}__isnull": True}).update(**{field: ""})


def restore_custom_name_nulls(apps, schema_editor):
    shopping_item = apps.get_model("kitchen", "ShoppingListItem")
    shopping_item.objects.filter(custom_name="").update(custom_name=None)


class Migration(migrations.Migration):

    dependencies = [
        ("kitchen", "0021_backfill_ingredient_name_en"),
    ]

    operations = [
        migrations.RunPython(validate_shopping_items, migrations.RunPython.noop),
        migrations.RemoveConstraint(
            model_name="shoppinglistitem",
            name="ingredient_or_custom_name",
        ),
        migrations.RunPython(convert_nulls_to_empty, restore_custom_name_nulls),
        migrations.AlterField(
            model_name="userprofile",
            name="bio",
            field=models.TextField(
                blank=True,
                help_text="A brief biography of the user (optional)",
                validators=[django.core.validators.MaxLengthValidator(700)],
                verbose_name="Bio",
            ),
        ),
        migrations.AlterField(
            model_name="recipe",
            name="description",
            field=models.TextField(
                blank=True,
                help_text="A brief description of the recipe",
                validators=[django.core.validators.MaxLengthValidator(1500)],
                verbose_name="Description",
            ),
        ),
        migrations.AlterField(
            model_name="recipe",
            name="notes",
            field=models.TextField(
                blank=True,
                help_text="Additional notes or tips for the recipe (optional)",
                validators=[django.core.validators.MaxLengthValidator(1500)],
                verbose_name="Notes",
            ),
        ),
        migrations.AlterField(
            model_name="recipe",
            name="cooking_method",
            field=models.CharField(
                blank=True,
                choices=[
                    ("baked", "Baked"),
                    ("stovetop", "Stovetop"),
                    ("microwaved", "Microwaved"),
                    ("no cook", "No Cook"),
                ],
                help_text=(
                    "The cooking method used for the recipe "
                    "(e.g., Baked, Stovetop, Microwaved, No Cook)"
                ),
                max_length=50,
                verbose_name="Cooking Method",
            ),
        ),
        migrations.AlterField(
            model_name="recipe",
            name="image_url",
            field=models.URLField(
                blank=True,
                help_text="A URL to an image of the finished dish (optional)",
                max_length=2048,
                validators=[kitchen.models.validate_image_url],
                verbose_name="Image URL",
            ),
        ),
        migrations.AlterField(
            model_name="recipeingredient",
            name="unit",
            field=models.CharField(
                blank=True,
                choices=[
                    ("g", "grams"),
                    ("kg", "kilograms"),
                    ("ml", "milliliters"),
                    ("l", "liters"),
                    ("tsp", "teaspoons"),
                    ("tbsp", "tablespoons"),
                    ("cup", "cups"),
                    ("pcs", "pieces"),
                    ("q.s.", "quantum sufficit (as needed)"),
                ],
                help_text="The unit of measurement for the ingredient (e.g., grams, cups)",
                max_length=10,
                verbose_name="Unit",
            ),
        ),
        migrations.AlterField(
            model_name="shoppinglistitem",
            name="custom_name",
            field=models.CharField(
                blank=True,
                help_text=(
                    "Name for custom items that are not in the ingredient "
                    "database (an item can have either an ingredient or a custom name, but not both)"
                ),
                max_length=255,
                verbose_name="Custom Name",
            ),
        ),
        migrations.AlterField(
            model_name="shoppinglistitem",
            name="unit",
            field=models.CharField(
                blank=True,
                choices=[
                    ("pcs", "pieces"),
                    ("g", "grams"),
                    ("kg", "kilograms"),
                    ("ml", "milliliters"),
                    ("l", "liters"),
                ],
                help_text="The unit of measurement for the ingredient (e.g., grams, cups)",
                max_length=10,
                verbose_name="Unit",
            ),
        ),
        migrations.AddConstraint(
            model_name="shoppinglistitem",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(ingredient__isnull=False, custom_name="")
                    | (models.Q(ingredient__isnull=True) & ~models.Q(custom_name=""))
                ),
                name="ingredient_or_custom_name",
            ),
        ),
    ]
