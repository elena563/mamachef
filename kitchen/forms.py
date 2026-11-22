from django import forms
from django.contrib.auth.models import User
from django.utils.translation import gettext_lazy as _

from functions.image_helpers import compress_image

from .models import Recipe, UserProfile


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
