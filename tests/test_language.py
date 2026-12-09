from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from functions.ingredient_validation import get_or_validate_ingredient
from functions.language_helpers import detect_input_language, translate_text
from kitchen.models import Recipe
from tests.helpers import KitchenTestCase

ENGLISH_TEXT = (
    "Today I want to prepare a delicious pasta dish with tomatoes and fresh basil for dinner. "
    "First boil the water and cook the pasta for about ten minutes, then add the sauce."
)
ITALIAN_TEXT = (
    "Oggi voglio preparare un delizioso piatto di pasta con pomodori e basilico fresco per cena. "
    "Prima far bollire l'acqua e cuocere la pasta per circa dieci minuti, poi aggiungere il sugo."
)
GERMAN_TEXT = (
    "Heute möchte ich ein leckeres Nudelgericht mit Tomaten und frischem Basilikum zum Abendessen "
    "zubereiten. Zuerst das Wasser kochen und die Nudeln etwa zehn Minuten garen."
)


def echo_translate(text, source, target):
    return f"[{target}] {text}"


def ingredient_translate(text, source, target):
    if source == "it":
        return "tomato"
    return "pomodoro"


class DetectInputLanguageTest(SimpleTestCase):
    def test_detects_english(self):
        lang, error = detect_input_language([ENGLISH_TEXT])

        self.assertEqual(lang, "en")
        self.assertIsNone(error)

    def test_detects_italian(self):
        lang, error = detect_input_language([ITALIAN_TEXT])

        self.assertEqual(lang, "it")
        self.assertIsNone(error)

    def test_aggregates_multiple_texts(self):
        lang, error = detect_input_language(["", "   ", ITALIAN_TEXT, "Cuocere la pasta."])

        self.assertEqual(lang, "it")
        self.assertIsNone(error)

    def test_unsupported_language(self):
        lang, error = detect_input_language([GERMAN_TEXT])

        self.assertIsNone(lang)
        self.assertIn("Not supported language", error)

    def test_empty_text(self):
        lang, error = detect_input_language(["", "   "])

        self.assertIsNone(lang)
        self.assertEqual(error, "Not enough text to detect the language")


class TranslateTextTest(SimpleTestCase):
    def test_empty_text_is_returned_unchanged(self):
        self.assertEqual(translate_text("", "en", "it"), "")
        self.assertEqual(translate_text("   ", "en", "it"), "   ")

    def test_delegates_to_argos_translator(self):
        with patch("functions.language_helpers._translate_cached", side_effect=echo_translate):
            self.assertEqual(translate_text("hello", "en", "it"), "[it] hello")

    def test_returns_empty_text_on_translation_failure(self):
        with patch("functions.language_helpers._translate_cached", side_effect=Exception):
            self.assertEqual(translate_text("hello", "en", "it"), "")


class IngredientLanguageTest(TestCase):
    def test_uses_provided_language_without_detection(self):
        with patch("functions.language_helpers._translate_cached", side_effect=ingredient_translate):
            ingredient, error = get_or_validate_ingredient("pomodoro", lang="it")

        self.assertIsNone(error)
        self.assertIsNotNone(ingredient)
        self.assertEqual(ingredient.name_it, "pomodoro")


class IngredientGlossaryTest(KitchenTestCase):
    def test_glossary_entry_skips_translation_and_validation(self):
        with patch("functions.ingredient_validation.translate_text") as mock_translate:
            ingredient, error = get_or_validate_ingredient("pecorino", lang="it")

        mock_translate.assert_not_called()
        self.assertIsNone(error)
        self.assertEqual(ingredient.name_en, "Pecorino Cheese")
        self.assertEqual(ingredient.name_it, "Pecorino")
        self.assertFalse(ingredient.countable)

    def test_non_glossary_invalid_ingredient_still_fails(self):
        ingredient, error = get_or_validate_ingredient("bottle", lang="en")

        self.assertIsNone(ingredient)
        self.assertIn("not a valid ingredient", error)


class RecipeMultilingualViewTest(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.client.login(username="testuser", password="testpass123")

    def recipe_data(self, name, description, steps, notes="", initial_steps=None):
        initial_steps = list(initial_steps or [])
        total_steps = max(len(initial_steps), len(steps))
        data = {
            "name": name,
            "description": description,
            "notes": notes,
            "difficulty": "easy",
            "cooking_method": "no cook",
            "preparation_time": 20,
            "servings": 2,
            "category": "Pasta",
            "ingredients-TOTAL_FORMS": "0",
            "ingredients-INITIAL_FORMS": "0",
            "ingredients-MIN_NUM_FORMS": "0",
            "ingredients-MAX_NUM_FORMS": "1000",
            "steps-TOTAL_FORMS": str(total_steps),
            "steps-INITIAL_FORMS": str(len(initial_steps)),
            "steps-MIN_NUM_FORMS": "0",
            "steps-MAX_NUM_FORMS": "1000",
        }
        for index in range(total_steps):
            data[f"steps-{index}-description"] = steps[index] if index < len(steps) else ""
            data[f"steps-{index}-timer"] = ""
            data[f"steps-{index}-order"] = str(index + 1)
            data[f"steps-{index}-used_ingredient_names"] = ""
            if index < len(initial_steps):
                data[f"steps-{index}-id"] = str(initial_steps[index].pk)
                data[f"steps-{index}-timer"] = initial_steps[index].timer or ""
        return data

    def test_create_italian_recipe_stores_both_languages(self):
        with (
            patch("kitchen.views.detect_input_language", return_value=("it", None)),
            patch("functions.language_helpers._translate_cached", side_effect=echo_translate),
        ):
            response = self.client.post(
                reverse("Kitchen:new_recipe"),
                self.recipe_data("Pasta al pomodoro", ITALIAN_TEXT, ["Cuocere la pasta."]),
            )

        self.assertEqual(response.status_code, 302)
        recipe = Recipe.objects.latest("id")
        self.assertEqual(recipe.name_it, "Pasta al pomodoro")
        self.assertEqual(recipe.name_en, "[en] Pasta al pomodoro")
        self.assertEqual(recipe.description_it, ITALIAN_TEXT)
        self.assertEqual(recipe.description_en, f"[en] {ITALIAN_TEXT}")
        step = recipe.steps.get(order=1)
        self.assertEqual(step.description_it, "Cuocere la pasta.")
        self.assertEqual(step.description_en, "[en] Cuocere la pasta.")

    def test_update_english_recipe_stores_both_languages(self):
        recipe = Recipe.objects.create(
            name_en="Old name",
            name_it="Vecchio nome",
            difficulty="easy",
            category="Pasta",
            author=self.user,
        )

        with (
            patch("kitchen.views.detect_input_language", return_value=("en", None)),
            patch("functions.language_helpers._translate_cached", side_effect=echo_translate),
        ):
            response = self.client.post(
                reverse("Kitchen:edit_recipe", args=[recipe.pk]),
                self.recipe_data("Tomato pasta", ENGLISH_TEXT, ["Boil the pasta."]),
            )

        self.assertEqual(response.status_code, 302)
        recipe.refresh_from_db()
        self.assertEqual(recipe.name_en, "Tomato pasta")
        self.assertEqual(recipe.name_it, "[it] Tomato pasta")
        self.assertEqual(recipe.description_en, ENGLISH_TEXT)
        self.assertEqual(recipe.description_it, f"[it] {ENGLISH_TEXT}")
        step = recipe.steps.get(order=1)
        self.assertEqual(step.description_en, "Boil the pasta.")
        self.assertEqual(step.description_it, "[it] Boil the pasta.")

    def test_update_without_changes_reuses_existing_translations(self):
        recipe = Recipe.objects.create(
            name_en="Tomato pasta",
            name_it="Pasta al pomodoro",
            description_en="Fresh tomato pasta.",
            description_it="Pasta al pomodoro fresco.",
            notes_en="",
            notes_it="",
            difficulty="easy",
            category="Pasta",
            author=self.user,
        )
        recipe.steps.create(
            description_en="Boil the pasta.",
            description_it="Cuocere la pasta.",
            order=1,
        )

        with (
            patch("kitchen.views.detect_input_language", return_value=("en", None)),
            patch("kitchen.views.translate_batch") as recipe_translate,
        ):
            response = self.client.post(
                reverse("Kitchen:edit_recipe", args=[recipe.pk]),
                self.recipe_data(
                    "Tomato pasta",
                    "Fresh tomato pasta.",
                    ["Boil the pasta."],
                    initial_steps=list(recipe.steps.all()),
                ),
            )

        self.assertEqual(response.status_code, 302)
        recipe_translate.assert_not_called()
        recipe.refresh_from_db()
        self.assertEqual(recipe.name_it, "Pasta al pomodoro")
        self.assertEqual(recipe.description_it, "Pasta al pomodoro fresco.")
        step = recipe.steps.get(order=1)
        self.assertEqual(step.description_it, "Cuocere la pasta.")

    def test_update_only_translates_changed_fields(self):
        recipe = Recipe.objects.create(
            name_en="Tomato pasta",
            name_it="Pasta al pomodoro",
            description_en="Fresh tomato pasta.",
            description_it="Pasta al pomodoro fresco.",
            notes_en="Serve hot.",
            notes_it="Servire caldo.",
            difficulty="easy",
            category="Pasta",
            author=self.user,
        )
        recipe.steps.create(
            description_en="Boil the pasta.",
            description_it="Cuocere la pasta.",
            order=1,
        )

        with (
            patch("kitchen.views.detect_input_language", return_value=("en", None)),
            patch(
                "kitchen.views.translate_batch",
                side_effect=lambda texts, source, target: [f"[{target}] {text}" for text in texts],
            ) as recipe_translate,
        ):
            response = self.client.post(
                reverse("Kitchen:edit_recipe", args=[recipe.pk]),
                self.recipe_data(
                    "Tomato soup",
                    "Fresh tomato pasta.",
                    ["Boil the pasta."],
                    notes="Serve hot.",
                    initial_steps=list(recipe.steps.all()),
                ),
            )

        self.assertEqual(response.status_code, 302)
        recipe_translate.assert_called_once_with(["Tomato soup"], "en", "it")
        recipe.refresh_from_db()
        self.assertEqual(recipe.name_it, "[it] Tomato soup")
        self.assertEqual(recipe.description_it, "Pasta al pomodoro fresco.")
        self.assertEqual(recipe.notes_it, "Servire caldo.")
        step = recipe.steps.get(order=1)
        self.assertEqual(step.description_it, "Cuocere la pasta.")

    def test_update_empty_fields_are_not_translated(self):
        recipe = Recipe.objects.create(
            name_en="Tomato pasta",
            name_it="Pasta al pomodoro",
            description_en="Fresh tomato pasta.",
            description_it="Pasta al pomodoro fresco.",
            notes_en="Serve hot.",
            notes_it="Servire caldo.",
            difficulty="easy",
            category="Pasta",
            author=self.user,
        )
        recipe.steps.create(
            description_en="Boil the pasta.",
            description_it="Cuocere la pasta.",
            order=1,
        )

        with (
            patch("kitchen.views.detect_input_language", return_value=("en", None)),
            patch("kitchen.views.translate_batch") as recipe_translate,
        ):
            response = self.client.post(
                reverse("Kitchen:edit_recipe", args=[recipe.pk]),
                self.recipe_data(
                    "Tomato pasta",
                    "",
                    ["Boil the pasta."],
                    initial_steps=list(recipe.steps.all()),
                ),
            )

        self.assertEqual(response.status_code, 302)
        recipe_translate.assert_not_called()
        recipe.refresh_from_db()
        self.assertEqual(recipe.name_it, "Pasta al pomodoro")
        self.assertEqual(recipe.description_it, "")
        self.assertEqual(recipe.notes_it, "")
        step = recipe.steps.get(order=1)
        self.assertEqual(step.description_it, "Cuocere la pasta.")
