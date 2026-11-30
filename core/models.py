from django.conf import settings
from django.contrib.auth.models import User
from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models
from django.utils import timezone
from datetime import timedelta


class Component(models.Model):
    CATEGORY_CHOICES = [
        ('frame', 'Frame'), ('motor', 'Motor'), ('esc', 'ESC'),
        ('fc', 'Flight Controller'), ('camera', 'Camera'), ('vtx', 'VTX'),
        ('receiver', 'Receiver'), ('antenna', 'Antenna'),
        ('battery', 'Battery'), ('propeller', 'Propeller'),
    ]
    STOCK_CHOICES = [
        ('in_stock', 'In stock'),
        ('temporarily_out', 'Temporarily out of stock'),
        ('out_of_stock', 'Out of stock (hidden from customers)'),
    ]

    brand = models.CharField(max_length=60, blank=True)
    name = models.CharField(max_length=100)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    color = models.CharField(max_length=40, blank=True)
    price = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    description = models.TextField(blank=True)
    image = models.ImageField(upload_to='components/', blank=True, null=True)
    seller_url = models.URLField(blank=True)

    stock_status = models.CharField(
        max_length=20, choices=STOCK_CHOICES, default='in_stock'
    )
    stock_quantity = models.PositiveIntegerField(default=0)

    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'{self.brand} {self.name}'.strip()


class Order(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL, null=True, blank=True,
    )
    full_name = models.CharField(max_length=100)
    email = models.EmailField()
    address_line1 = models.CharField(max_length=200)
    address_line2 = models.CharField(max_length=200, blank=True)
    city = models.CharField(max_length=100)
    postal_code = models.CharField(max_length=20)
    country = models.CharField(max_length=100)
    notes = models.TextField(blank=True)

    subtotal = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    delivery_cost = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    total_price = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'Order #{self.pk} — {self.full_name}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    component = models.ForeignKey(Component, on_delete=models.SET_NULL, null=True)
    component_name = models.CharField(max_length=100)
    quantity = models.PositiveIntegerField()
    unit_price = models.DecimalField(max_digits=8, decimal_places=2)

    @property
    def line_total(self):
        return self.unit_price * self.quantity

class Article(models.Model):
    CATEGORY_CHOICES = [
        ('tactics', 'Military Tactics'),
        ('ew_interference', 'EW & Interference'),
        ('international_law', 'International Law'),
        ('civilian_piloting', 'Civilian Piloting'),
    ]

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True, blank=True)
    category = models.CharField(max_length=30, choices=CATEGORY_CHOICES)
    summary = models.CharField(max_length=300, blank=True,
                               help_text='Short teaser shown on the list page.')
    body = models.TextField(help_text='Main content. Plain text or basic HTML.')
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def save(self, *args, **kwargs):
        if not self.slug:
            from django.utils.text import slugify
            self.slug = slugify(self.title)
        super().save(*args, **kwargs)

    def __str__(self):
        return self.title

class EmailToken(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    code = models.CharField(max_length=6)
    purpose = models.CharField(max_length=20)  # 'register', 'login', 'reset'
    created_at = models.DateTimeField(auto_now_add=True)

    def is_valid(self):
        # Code expires in 30 minutes
        return timezone.now() < self.created_at + timedelta(minutes=30)

    def __str__(self):
        return f"{self.user.email} - {self.purpose} - {self.code}"

class WishlistItem(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    component = models.ForeignKey(Component, on_delete=models.CASCADE)
    added_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'component') # Prevents adding the same item twice

class Review(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    rating = models.FloatField(validators=[MinValueValidator(0.5), MaxValueValidator(5.0)])
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    # It can be for a specific product OR for the website in general
    component = models.ForeignKey(Component, on_delete=models.CASCADE, null=True, blank=True)
    is_website_review = models.BooleanField(default=False)

    def __str__(self):
        return f"Review by {self.user.username} - {self.rating} Stars"