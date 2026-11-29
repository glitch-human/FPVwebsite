"""
URL configuration for project_dv project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import path, include

# Import the admin views we created
from core.admin_views import AdminLoginView, admin_verify_otp

urlpatterns = [
    # 1. Override the default admin login with our custom OTP flow
    path('admin/login/', AdminLoginView.as_view(), name='admin_login'),
    path('admin/verify-otp/', admin_verify_otp, name='admin_verify_otp'),

    # 2. The rest of the admin
    path('admin/', admin.site.urls),

    # 3. Auth (Logout is still handled by Django)
    path('accounts/logout/', auth_views.LogoutView.as_view(), name='logout'),

    # 4. Your app URLs
    path('', include('core.urls')),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)