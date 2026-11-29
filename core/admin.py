from django.contrib import admin
from .models import Component, Order, OrderItem
from .models import Article
from .admin_forms import EmailAdminAuthenticationForm

# Change the admin login form to use Email
admin.site.login_form = EmailAdminAuthenticationForm
admin.site.site_header = "PROJECT DV ADMIN"
admin.site.site_title = "PROJECT DV"

# ... rest of your admin registrations ...
@admin.register(Component)
class ComponentAdmin(admin.ModelAdmin):
    list_display = ('brand', 'name', 'category', 'price', 'stock_status',
                    'stock_quantity', 'is_active', 'created_at')
    list_editable = ('price', 'stock_status', 'stock_quantity', 'is_active')
    list_filter = ('category', 'stock_status', 'is_active', 'brand')
    search_fields = ('name', 'brand', 'description')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ('component', 'component_name', 'quantity', 'unit_price')


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'full_name', 'email', 'total_price', 'created_at')
    list_filter = ('created_at', 'country')
    search_fields = ('full_name', 'email')
    readonly_fields = ('created_at',)
    inlines = [OrderItemInline]


@admin.register(Article)
class ArticleAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'is_published', 'created_at')
    list_editable = ('is_published',)
    list_filter = ('category', 'is_published')
    search_fields = ('title', 'body')
    prepopulated_fields = {'slug': ('title',)}