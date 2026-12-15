from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "Kitchen"


urlpatterns = [
    path("", views.home, name="home"),
    # Authentication
    path("login/", auth_views.LoginView.as_view(template_name="login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register, name="register"),
    # pages
    path("recipes/", views.recipes, name="recipes"),
    path("recipe/<int:pk>/", views.recipe_detail, name="recipe_detail"),
    path("recipe/<int:pk>/guided_mode/", views.guided_mode, name="guided_mode"),
    path("profile/", views.profile, name="profile"),
    path("shopping_list/", views.shopping_list, name="shopping_list"),
    # crud
    path("recipe/new_recipe/", views.RecipeCreateView.as_view(), name="new_recipe"),
    path("recipe/<int:pk>/edit/", views.RecipeUpdateView.as_view(), name="edit_recipe"),
    path("recipe/<int:pk>/delete/", views.recipe_delete, name="delete_recipe"),
    path("recipe/<int:pk>/toggle_favorites/", views.toggle_favorites, name="toggle_favorites"),
    path("recipe/add_to_list/", views.add_to_list, name="add_to_list"),
    path("shopping_list/item/<int:item_id>/bought/", views.toggle_item_bought, name="toggle_item_bought"),
    path("shopping_list/export_pdf/", views.export_pdf, name="export_pdf"),
    path("api/ingredients/autocomplete/", views.ingredient_autocomplete, name="ingredient_autocomplete"),
    path("shopping_list/item/<int:item_id>/update/", views.update_shopping_item, name="update_shopping_item"),
    path("shopping_list/item/add/", views.add_shopping_item, name="add_shopping_item"),
    path("shopping_list/item/<int:item_id>/delete/", views.delete_shopping_item, name="delete_shopping_item"),
    path("shopping_list/delete_bought/", views.delete_bought_items, name="delete_bought_items"),
    path("shopping_list/clear/", views.clear_shopping_list, name="clear_shopping_list"),
    path("shopping_list/rename/", views.rename_shopping_list, name="rename_shopping_list"),
]
