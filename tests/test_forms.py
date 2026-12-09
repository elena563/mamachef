import os
import tempfile
from unittest.mock import Mock, patch

import requests
from django.contrib.auth.models import User
from django.contrib.messages.storage.fallback import FallbackStorage
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from functions.recipe_helpers import save_list_items
from kitchen.forms import RecipeForm, RecipeIngredientFormSet, StepFormSet
from kitchen.models import Recipe, RecipeIngredient
from tests.helpers import ImageMixin, KitchenTestCase


class RecipeFormTest(TestCase, ImageMixin):
    def valid_data(self):
        return {
            "name": "Test Recipe",
            "description": "This is a test recipe.",
            "difficulty": "easy",
            "preparation_time": 30,
            "servings": 4,
            "cooking_method": "baked",
            "category": "Dessert",
        }

    def test_recipe_form_valid(self):
        form = RecipeForm(data=self.valid_data())
        self.assertTrue(form.is_valid())
        recipe = form.save()
        self.assertEqual(Recipe.objects.count(), 1)
        self.assertEqual(recipe.name, "Test Recipe")

    def test_update_recipe(self):
        recipe = Recipe.objects.create(name="Old Name")
        data = self.valid_data()
        data["name"] = "New Name"
        form = RecipeForm(data=data, instance=recipe)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        recipe.refresh_from_db()
        self.assertEqual(recipe.name, "New Name")

    def test_recipe_form_required_fields(self):
        form_data = {
            "name": "",
            "description": "This is a test recipe.",
            "difficulty": "Easy",
            "preparation_time": 30,
            "servings": 4,
            "cooking_method": "Baked",
            "category": "Dessert",
        }
        form = RecipeForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)

    def test_recipe_form_validation_errors(self):
        form_data = {
            "name": "A" * 256,  # Exceeds max_length
            "description": "This is a test recipe.",
            "difficulty": "InvalidChoice",  # Not in choices
            "preparation_time": -5,  # Invalid negative value
            "servings": 0,  # Invalid value less than min
            "cooking_method": "Baked",
            "category": "Dessert",
        }
        form = RecipeForm(data=form_data)
        self.assertFalse(form.is_valid())
        self.assertIn("name", form.errors)
        self.assertIn("difficulty", form.errors)
        self.assertIn("preparation_time", form.errors)
        self.assertIn("servings", form.errors)

    def test_image_asset_and_url_not_both(self):
        data = self.valid_data()
        data["image_url"] = "https://example.com/x.jpg"
        upload = self.make_upload(name="dish.png")
        response = Mock(headers={"Content-Type": "image/png"})
        with patch("kitchen.forms.requests.get", return_value=response):
            form = RecipeForm(data=data, files={"image_asset": upload})
            self.assertFalse(form.is_valid())
            self.assertIn("__all__", form.errors)

    def test_image_url_is_checked(self):
        data = self.valid_data()
        data["image_url"] = "https://example.com/x.jpg"
        response = Mock(headers={"Content-Type": "image/jpeg"})
        with patch("kitchen.forms.requests.get", return_value=response) as mock_get:
            form = RecipeForm(data=data)
            self.assertTrue(form.is_valid(), form.errors)

        mock_get.assert_called_once_with(
            "https://example.com/x.jpg", stream=True, timeout=3, allow_redirects=False
        )
        response.close.assert_called_once()

    def test_image_url_must_point_to_an_image(self):
        data = self.valid_data()
        data["image_url"] = "https://example.com/page"
        response = Mock(headers={"Content-Type": "text/html"})
        with patch("kitchen.forms.requests.get", return_value=response):
            form = RecipeForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn("image_url", form.errors)

    def test_image_url_network_error_is_invalid(self):
        data = self.valid_data()
        data["image_url"] = "https://example.com/x.jpg"
        with patch("kitchen.forms.requests.get", side_effect=requests.RequestException):
            form = RecipeForm(data=data)
        self.assertFalse(form.is_valid())
        self.assertIn("image_url", form.errors)

    def test_image_url_not_checked_when_unchanged(self):
        recipe = Recipe.objects.create(
            name="Test",
            difficulty="easy",
            category="Meat",
            image_url="https://example.com/x.jpg",
        )
        data = self.valid_data()
        data["image_url"] = recipe.image_url
        with patch("kitchen.forms.requests.get") as mock_get:
            form = RecipeForm(data=data, instance=recipe)
            self.assertTrue(form.is_valid(), form.errors)
        mock_get.assert_not_called()

    def test_update_other_user_recipe_denied(self):
        other_user = User.objects.create_user(username="other", password="pass")
        recipe = Recipe.objects.create(name="tomato pasta", author=other_user)
        self.client.login(username="myuser", password="pass")
        response = self.client.post(reverse("Kitchen:edit_recipe", args=[recipe.pk]), self.valid_data())
        self.assertIn(response.status_code, [302, 403])
        recipe.refresh_from_db()
        self.assertEqual(recipe.name, "tomato pasta")  # unchanged


class RecipeFormSetTest(KitchenTestCase):
    def setUp(self):
        super().setUp()
        self.factory = RequestFactory()

    def _request(self, data):
        request = self.factory.post("/dummy-url/", data)
        request.session = {}
        request._messages = FallbackStorage(request)
        return request

    def ingredient_data(self, rows):
        data = {
            "ingredients-TOTAL_FORMS": str(len(rows)),
            "ingredients-INITIAL_FORMS": "0",
            "ingredients-MIN_NUM_FORMS": "0",
            "ingredients-MAX_NUM_FORMS": "1000",
        }
        for index, row in enumerate(rows):
            for field, value in row.items():
                data[f"ingredients-{index}-{field}"] = value
        return data

    def test_saves_valid_ingredients(self):
        data = self.ingredient_data(
            [
                {"ingredient_name": "Tomatoes", "quantity": "2", "unit": "pcs"},
                {"ingredient_name": "Flour", "quantity": "1", "unit": "g"},
            ]
        )
        formset = RecipeIngredientFormSet(
            data, instance=self.recipe, prefix="ingredients", form_kwargs={"lang": "en"}
        )
        self.assertTrue(formset.is_valid(), formset.errors)
        formset.save()
        self.assertEqual(RecipeIngredient.objects.filter(recipe=self.recipe).count(), 2)

    def test_invalid_ingredient_is_rejected(self):
        data = self.ingredient_data([{"ingredient_name": "InvalidIngredient", "quantity": "1", "unit": "pcs"}])
        formset = RecipeIngredientFormSet(
            data, instance=self.recipe, prefix="ingredients", form_kwargs={"lang": "en"}
        )
        self.assertFalse(formset.is_valid())

    def test_saves_steps(self):
        data = {
            "steps-TOTAL_FORMS": "1",
            "steps-INITIAL_FORMS": "0",
            "steps-MIN_NUM_FORMS": "0",
            "steps-MAX_NUM_FORMS": "1000",
            "steps-0-description": "Chop the tomatoes.",
            "steps-0-timer": "5",
            "steps-0-order": "1",
            "steps-0-used_ingredient_names": "",
        }
        formset = StepFormSet(data, instance=self.recipe, prefix="steps")
        self.assertTrue(formset.is_valid(), formset.errors)
        formset.save()
        self.assertEqual(self.recipe.steps.count(), 1)
        self.assertEqual(self.recipe.steps.get(order=1).description, "Chop the tomatoes.")

    def test_save_list_items(self):
        data = {
            "item": ["Sugar", "Bottle"],
            "quantity": ["1", "2"],
            "unit": ["kg", "kg"],
            "bought": [False, False],
        }
        request = self._request(data)
        result = save_list_items(request, self.shopping_list)

        self.assertTrue(result)
        self.assertEqual(self.shopping_list.items.count(), 2)
        self.assertEqual(self.shopping_list.items.first().ingredient.name, "Sugar")
        self.assertEqual(self.shopping_list.items.last().custom_name, "Bottle")


class RecipeImageCompressionTest(TestCase, ImageMixin):
    def test_upload_compresses_to_webp(self):
        upload = self.make_upload(name="dish.png")
        form = RecipeForm(
            data={"name": "Test", "difficulty": "easy", "category": "Meat"}, files={"image_asset": upload}
        )
        self.assertTrue(form.is_valid(), form.errors)

        recipe = form.save()
        self.assertTrue(recipe.image_asset.name.endswith(".webp"))
        recipe.image_asset.open()
        self.assertEqual(Image.open(recipe.image_asset).format, "WEBP")

    def test_replacing_image_deletes_old_file(self):
        with (
            tempfile.TemporaryDirectory() as media,
            override_settings(MEDIA_ROOT=media),
        ):
            first = RecipeForm(
                data={"name": "First", "difficulty": "easy", "category": "Meat"},
                files={"image_asset": self.make_upload(name="a.png")},
            )
            recipe = first.save()
            old_path = recipe.image_asset.path
            self.assertTrue(os.path.exists(old_path))

            second = RecipeForm(
                data={"name": "First", "difficulty": "easy", "category": "Meat"},
                files={"image_asset": self.make_upload(name="b.png")},
                instance=recipe,
            )
            second.save()
            self.assertFalse(os.path.exists(old_path))
