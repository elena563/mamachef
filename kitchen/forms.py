import requests
from django import forms
from django.contrib.auth.models import User
from django.forms import inlineformset_factory
from django.utils.translation import gettext_lazy as _

from functions.image_helpers import compress_image
from functions.ingredient_validation import get_or_validate_ingredient, validate_quantity_unit

from .models import Recipe, RecipeIngredient, Step, UserProfile

INGREDIENT_PREFIX = "ingredients"
STEP_PREFIX = "steps"


class RecipeForm(forms.ModelForm):
    class Meta:
        model = Recipe
        fields = [
            "image_asset",
            "image_url",
            "name",
            "description",
            "notes",
            "difficulty",
            "cooking_method",
            "preparation_time",
            "servings",
            "category",
        ]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 4}),
            "notes": forms.Textarea(attrs={"rows": 3}),
        }
        labels = {
            "image_asset": _("Image"),
            "image_url": _("Image URL"),
            "name": _("Recipe Name"),
            "description": _("Description"),
            "notes": _("Notes"),
            "difficulty": _("Difficulty"),
            "cooking_method": _("Cooking Method"),
            "preparation_time": _("Preparation Time (minutes)"),
            "servings": _("Servings"),
            "category": _("Category"),
        }
        help_texts = {
            "preparation_time": _("Enter the time in minutes"),
            "image_url": _("Provide an image file or an image URL"),
        }

    def clean(self):
        cleaned_data = super().clean()
        image_asset = cleaned_data.get("image_asset")
        image_url = cleaned_data.get("image_url")

        if image_asset and image_url:
            raise forms.ValidationError(_("Provide either an image file or an image URL, not both."))

        return cleaned_data

    def clean_image_url(self):
        url = self.cleaned_data.get("image_url")
        if not url or "image_url" not in self.changed_data:
            return url

        try:
            response = requests.get(url, stream=True, timeout=3, allow_redirects=False)
        except requests.RequestException:
            raise forms.ValidationError(_("Could not verify the image URL. Please check the link."))

        try:
            content_type = response.headers.get("Content-Type", "")
            if not content_type.lower().startswith("image/"):
                raise forms.ValidationError(_("The URL does not point to an image."))
        finally:
            response.close()

        return url

    def save(self, commit=True):
        instance = super().save(commit=False)
        if commit:
            if instance.image_asset:
                old_asset = None
                if self.instance.pk:
                    old_asset = (
                        Recipe.objects.filter(pk=self.instance.pk)
                        .values_list("image_asset", flat=True)
                        .first()
                    )
                if not old_asset or old_asset != instance.image_asset.name:
                    instance.image_asset = compress_image(instance.image_asset)
                    instance.save()
                    if old_asset:
                        instance.image_asset.storage.delete(old_asset)
                else:
                    instance.save()
            else:
                instance.save()
            self.save_m2m()
        return instance


class RecipeIngredientForm(forms.ModelForm):
    ingredient_name = forms.CharField(max_length=255, required=False)

    class Meta:
        model = RecipeIngredient
        fields = ["quantity", "unit"]

    def __init__(self, *args, lang=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.lang = lang
        if self.instance.pk:
            self.fields["ingredient_name"].initial = self.instance.ingredient.name
        else:
            self.fields["ingredient_name"].initial = ""

    def clean(self):
        cleaned_data = super().clean()
        if self._errors:
            return cleaned_data

        name = (cleaned_data.get("ingredient_name") or "").strip()
        quantity = cleaned_data.get("quantity")
        unit = cleaned_data.get("unit") or ""

        if not name and quantity is None:
            if not self.instance.pk:
                cleaned_data["DELETE"] = True
            return cleaned_data
        if not name:
            self.add_error("ingredient_name", _("Ingredient name is required."))
            return cleaned_data

        if self.instance.pk and name == self.instance.ingredient.name:
            ingredient = self.instance.ingredient
        else:
            ingredient, error = get_or_validate_ingredient(name, self.lang)
            if error:
                self.add_error("ingredient_name", error)
                return cleaned_data

        quantity_value = str(quantity) if quantity is not None else None
        is_valid, error = validate_quantity_unit(quantity_value, unit, ingredient)
        if not is_valid:
            self.add_error("quantity", error)
            return cleaned_data

        self.instance.ingredient = ingredient
        return cleaned_data


class StepForm(forms.ModelForm):
    used_ingredient_names = forms.CharField(
        required=False, widget=forms.HiddenInput(attrs={"class": "used-ingredients-hidden"})
    )

    class Meta:
        model = Step
        fields = ["description", "timer", "order"]
        widgets = {"order": forms.HiddenInput}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["order"].required = False
        if self.instance.pk:
            names = [ingredient.name for ingredient in self.instance.used_ingredients.all()]
        else:
            names = []
        self.used_names = set(names)
        self.fields["used_ingredient_names"].initial = ",".join(names)

    def clean_order(self):
        order = self.cleaned_data.get("order")
        return 1 if order is None else order


RecipeIngredientFormSet = inlineformset_factory(
    Recipe,
    RecipeIngredient,
    form=RecipeIngredientForm,
    extra=1,
    can_delete=True,
)

StepFormSet = inlineformset_factory(
    Recipe,
    Step,
    form=StepForm,
    extra=1,
    can_delete=True,
)


class UserForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["username", "email"]
        labels = {
            "username": "Username",
            "email": "Email",
        }


class UserProfileForm(forms.ModelForm):
    class Meta:
        model = UserProfile
        fields = ["bio", "profile_picture"]
        labels = {
            "bio": "Bio",
            "profile_picture": "Profile Picture",
        }

    def save(self, commit=True):
        instance = super().save(commit=False)
        if commit:
            if instance.profile_picture:
                old_pic = None
                if self.instance.pk:
                    old_pic = (
                        UserProfile.objects.filter(pk=self.instance.pk)
                        .values_list("profile_picture", flat=True)
                        .first()
                    )
                if not old_pic or old_pic != instance.profile_picture.name:
                    instance.profile_picture = compress_image(instance.profile_picture)
                    instance.save()
                    if old_pic:
                        instance.profile_picture.storage.delete(old_pic)
                else:
                    instance.save()
            else:
                instance.save()
            self.save_m2m()
        return instance
