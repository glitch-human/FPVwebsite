from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),

    # --- NEW AUTH & OTP FLOW ---
    path('accounts/register/', views.register, name='register'),
    path('accounts/register/verify/', views.verify_register, name='verify_register'),

    path('accounts/login/', views.custom_login, name='login'),
    path('accounts/login/verify/', views.verify_login, name='verify_login'),

    path('accounts/password_reset/', views.custom_password_reset, name='password_reset'),
    path('accounts/password_reset/verify/', views.verify_reset, name='verify_reset'),
    path('accounts/password_reset/confirm/', views.custom_password_reset, name='reset_confirm'),

    # --- COMPONENTS ---
    path('components/', views.components, name='components'),
    path('components/category/<slug:category>/',
         views.components, name='components_by_category'),
    path('components/add/', views.component_add, name='component_add'),
    path('components/<int:pk>/', views.component_detail, name='component_detail'),
    path('components/<int:pk>/delete/',
         views.component_delete, name='component_delete'),

    # --- KNOWLEDGE ---
    path('knowledge/', views.knowledge, name='knowledge'),
    path('knowledge/add/', views.article_add, name='article_add'),
    path('knowledge/category/<slug:category>/',
         views.knowledge, name='knowledge_by_category'),
    path('knowledge/<int:pk>/delete/',
         views.article_delete, name='article_delete'),
    path('knowledge/<slug:slug>/',
         views.article_detail, name='article_detail'),

    # --- CART & CHECKOUT ---
    path('cart/', views.cart_view, name='cart'),
    path('cart/add/<int:pk>/', views.add_to_cart, name='add_to_cart'),
    path('cart/update/<int:pk>/', views.cart_update, name='cart_update'),

    path('checkout/', views.checkout, name='checkout'),
    path('checkout/success/<int:pk>/',
         views.checkout_success, name='checkout_success'),
    path('about/', views.about, name='about'),
    path('user-dashboard/', views.staff_dashboard, name='user_dashboard'),
    path('user-dashboard/reset-password/<int:user_id>/', views.staff_reset_password, name='user_reset_password'),
    path('user-dashboard/change-role/<int:user_id>/', views.staff_change_role, name='user_change_role'),
    path('profile/', views.user_profile, name='profile'),
    # Global Search
    path('search/', views.global_search, name='global_search'),

    # Wishlist
    path('wishlist/', views.wishlist_view, name='wishlist'),
    path('wishlist/add/<int:pk>/', views.add_to_wishlist, name='add_to_wishlist'),

    # Reviews
    path('reviews/', views.website_reviews, name='website_reviews'),
    path('reviews/submit/', views.submit_review, name='submit_review'),
]