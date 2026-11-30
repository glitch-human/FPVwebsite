import hashlib
import json
import logging
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from .admin_views import admin_verify_otp
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.core.cache import cache
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from .utils import generate_and_send_otp
from django.contrib.auth.decorators import login_required
from .models import Component, Order, OrderItem, Article, EmailToken, WishlistItem, Review
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.conf import settings

from .forms import (
    ArticleForm,
    CheckoutForm,
    ComponentForm,
    OTPVerifyForm,
    PasswordResetConfirmForm,
    PasswordResetVerifyForm,
    RegisterForm,
)

logger = logging.getLogger(__name__)

# ============================================================
# RSS NEWS SETTINGS
# ============================================================
RSS2JSON_ENDPOINT = "https://api.rss2json.com/v1/api.json"
DRONE_NEWS_FEEDS = [
    ("https://dronexl.co/feed/", "CIVILIAN / FPV"),
    ("https://www.thedrive.com/the-war-zone/rss", "MILITARY / EW"),
    ("https://dronedj.com/feed/", "GENERAL / INDUSTRY"),
]
RSS_CACHE_SECONDS = 15 * 60
RSS_ERROR_CACHE_SECONDS = 5 * 60


def _get_rss_items(feed_url):
    cache_key = "project_dv_rss_" + hashlib.sha256(feed_url.encode("utf-8")).hexdigest()[:20]
    cached_items = cache.get(cache_key)
    if cached_items is not None:
        return cached_items

    query_string = urlencode({"rss_url": feed_url})
    request_url = f"{RSS2JSON_ENDPOINT}?{query_string}"
    request = Request(
        request_url,
        headers={
            "User-Agent": "PROJECT-DV/1.0 (+https://dav1nc1.pythonanywhere.com/)",
            "Accept": "application/json",
        },
    )

    try:
        with urlopen(request, timeout=4) as response:
            raw_data = response.read(1_000_000)

        payload = json.loads(raw_data.decode("utf-8"))
        if payload.get("status") != "ok":
            raise ValueError(payload.get("message", "RSS conversion failed"))

        items = payload.get("items", [])
        if not isinstance(items, list):
            items = []

        cache.set(cache_key, items, RSS_CACHE_SECONDS)
        return items
    except Exception as exc:
        logger.warning("PROJECT DV RSS fetch failed for %s: %s", feed_url, exc)
        cache.set(cache_key, [], RSS_ERROR_CACHE_SECONDS)
        return []


def get_drone_news():
    news_items = []
    for feed_url, category in DRONE_NEWS_FEEDS:
        for item in _get_rss_items(feed_url)[:3]:
            title = str(item.get("title") or "").strip()
            link = str(item.get("link") or "").strip()
            published = str(item.get("pubDate") or "").strip()

            if not title or not link:
                continue
            if urlsplit(link).scheme not in ("http", "https"):
                continue

            news_items.append({
                "title": title,
                "link": link,
                "date": published[:16] if published else "",
                "category": category,
            })

    news_items.sort(key=lambda item: item["date"], reverse=True)
    return news_items[:9]


# ============================================================
# 1. CORE PAGES & HOMEPAGE
# ============================================================

def home(request):
    recent_news = []
    latest_components = Component.objects.filter(is_active=True).exclude(stock_status="out_of_stock").order_by(
        "-created_at")[:6]

    for component in latest_components:
        description = component.description.strip() if component.description else ""
        if not description:
            description = f"New {component.get_category_display().lower()} added to the hardware catalogue."
        recent_news.append({
            "title": f"{component.brand} {component.name}".strip(),
            "tag": "NEW FPV HARDWARE",
            "date": component.created_at,
            "url": reverse("component_detail", kwargs={"pk": component.pk}),
            "desc": description[:220],
        })

    recent_news.sort(key=lambda item: item["date"], reverse=True)
    drone_news = get_drone_news()

    website_reviews = Review.objects.filter(is_website_review=True)
    avg_website_rating = round(sum(r.rating for r in website_reviews) / len(website_reviews),
                               1) if website_reviews else 0

    user_wishlist = []
    if request.user.is_authenticated:
        user_wishlist = list(WishlistItem.objects.filter(user=request.user).values_list('component_id', flat=True))

    return render(request, "core/home.html", {
        "recent_news": recent_news,
        "drone_news": drone_news,
        "avg_website_rating": avg_website_rating,
        "website_review_count": website_reviews.count(),
        "user_wishlist": user_wishlist,
        "wishlist_count": get_wishlist_count(request), # <-- ADD THIS
    })

def about(request):
    return render(request, "core/about.html")


# ============================================================
# 2. AUTHENTICATION
# ============================================================

def register(request):
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False
            user.save()
            generate_and_send_otp(user, "register")
            request.session["pre_auth_user_id"] = user.id
            return redirect("verify_register")
    else:
        form = RegisterForm()
    return render(request, "core/register.html", {"form": form})


def verify_register(request):
    user_id = request.session.get("pre_auth_user_id")
    if not user_id:
        return redirect("register")
    if request.method == "POST":
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data["code"]
            token = EmailToken.objects.filter(user_id=user_id, purpose="register", code=code).first()
            if token and token.is_valid():
                user = get_object_or_404(User, id=user_id)
                user.is_active = True
                user.save()
                token.delete()
                login(request, user, backend="core.backends.EmailBackend")
                request.session.pop("pre_auth_user_id", None)
                return redirect("home")
            form.add_error("code", "Invalid or expired code.")
    else:
        form = OTPVerifyForm()
    return render(request, "core/verify.html", {"form": form, "title": "Verify Account"})


def custom_login(request):
    if request.user.is_authenticated:
        return redirect("home")
    from .forms import EmailLoginForm
    if request.method == "POST":
        form = EmailLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            generate_and_send_otp(user, "login")
            request.session["pre_auth_user_id"] = user.id
            return redirect("verify_login")
    else:
        form = EmailLoginForm()
    return render(request, "core/login.html", {"form": form})


def verify_login(request):
    user_id = request.session.get("pre_auth_user_id")
    if not user_id:
        return redirect("login")
    if request.method == "POST":
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data["code"]
            token = EmailToken.objects.filter(user_id=user_id, purpose="login", code=code).first()
            if token and token.is_valid():
                user = get_object_or_404(User, id=user_id)
                token.delete()
                login(request, user, backend="core.backends.EmailBackend")
                request.session.pop("pre_auth_user_id", None)
                return redirect("home")
            form.add_error("code", "Invalid or expired code.")
    else:
        form = OTPVerifyForm()
    return render(request, "core/verify.html", {"form": form, "title": "2FA Login"})


def custom_password_reset(request):
    if request.method == "POST":
        email = (request.POST.get("email") or "").strip()
        user = User.objects.filter(email__iexact=email).first()
        if user:
            generate_and_send_otp(user, "reset")
            request.session["reset_user_id"] = user.id
        return redirect("verify_reset")
    return render(request, "core/reset_request.html")


def verify_reset(request):
    user_id = request.session.get("reset_user_id")
    if not user_id:
        return redirect("login")
    if request.method == "POST":
        form = PasswordResetVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data["code"]
            new_password = form.cleaned_data["new_password"]
            token = EmailToken.objects.filter(user_id=user_id, purpose="reset", code=code).first()
            if token and token.is_valid():
                user = get_object_or_404(User, id=user_id)
                user.set_password(new_password)
                user.save()
                token.delete()
                request.session.pop("reset_user_id", None)
                request.session.pop("reset_verified", None)
                messages.success(request, "Password updated successfully. Please log in.")
                return redirect("login")
            form.add_error("code", "Invalid or expired code.")
    else:
        form = PasswordResetVerifyForm()
    return render(request, "core/reset_verify.html", {"form": form})


def custom_password_reset_confirm(request):
    user_id = request.session.get("reset_user_id")
    is_verified = request.session.get("reset_verified")
    if not user_id or not is_verified:
        return redirect("password_reset")
    if request.method == "POST":
        form = PasswordResetConfirmForm(request.POST)
        if form.is_valid():
            user = get_object_or_404(User, id=user_id)
            user.set_password(form.cleaned_data["new_password"])
            user.save()
            request.session.pop("reset_user_id", None)
            request.session.pop("reset_verified", None)
            messages.success(request, "Password updated successfully. Please log in.")
            return redirect("login")
    else:
        form = PasswordResetConfirmForm()
    return render(request, "core/reset_confirm.html", {"form": form})


# ============================================================
# 3. COMPONENTS
# ============================================================

def components(request, category=None):
    items = Component.objects.filter(is_active=True).exclude(stock_status="out_of_stock")
    category_query = request.GET.get("category", "").strip()
    active_category = category_query or category
    if active_category:
        items = items.filter(category=active_category)

    query = request.GET.get('q', '').strip()
    if query:
        matching_categories = [
            code for code, label in Component.CATEGORY_CHOICES
            if query.lower() in label.lower()
        ]
        items = items.filter(
            Q(name__icontains=query) | Q(brand__icontains=query) |
            Q(description__icontains=query) | Q(category__in=matching_categories)
        )

    selected_brands = request.GET.getlist("brand")
    if selected_brands:
        items = items.filter(brand__in=selected_brands)

    selected_colors = request.GET.getlist("color")
    if selected_colors:
        items = items.filter(color__in=selected_colors)

    min_price = request.GET.get("min_price", "").strip()
    max_price = request.GET.get("max_price", "").strip()
    if min_price:
        try:
            items = items.filter(price__gte=float(min_price))
        except (TypeError, ValueError):
            pass
    if max_price:
        try:
            items = items.filter(price__lte=float(max_price))
        except (TypeError, ValueError):
            pass

    sort = request.GET.get("sort", "name")
    sort_map = {"name": ("category", "brand", "name"), "price_asc": ("price",), "price_desc": ("-price",),
                "newest": ("-created_at",)}
    items = items.order_by(*sort_map.get(sort, sort_map["name"]))

    available_brands = Component.objects.filter(is_active=True).exclude(brand="").values_list("brand",
                                                                                              flat=True).distinct().order_by(
        "brand")
    available_colors = Component.objects.filter(is_active=True).exclude(color="").values_list("color",
                                                                                              flat=True).distinct().order_by(
        "color")

    form = ComponentForm() if request.user.is_staff else None
    category_display = dict(Component.CATEGORY_CHOICES).get(active_category) if active_category else None

    user_wishlist = []
    if request.user.is_authenticated:
        user_wishlist = list(WishlistItem.objects.filter(user=request.user).values_list('component_id', flat=True))

    return render(request, "core/components.html", {
        "items": items, "form": form, "q": query,
        "current_category": active_category, "current_category_display": category_display,
        "selected_brands": selected_brands, "selected_colors": selected_colors,
        "min_price": min_price, "max_price": max_price, "sort": sort,
        "available_brands": available_brands, "available_colors": available_colors,
        "user_wishlist": user_wishlist,
        "wishlist_count": get_wishlist_count(request), # <-- ADD THIS
    })


def component_detail(request, pk):
    queryset = Component.objects.all()
    if not request.user.is_staff:
        queryset = queryset.exclude(stock_status="out_of_stock")
    item = get_object_or_404(queryset, pk=pk)

    reviews = Review.objects.filter(component=item).order_by('-created_at')
    avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else 0

    in_wishlist = False
    if request.user.is_authenticated:
        in_wishlist = WishlistItem.objects.filter(user=request.user, component=item).exists()

    return render(request, "core/component_detail.html", {
        "item": item, "reviews": reviews, "avg_rating": avg_rating, "in_wishlist": in_wishlist
    })


@staff_member_required
@require_POST
def component_add(request):
    form = ComponentForm(request.POST, request.FILES)
    if form.is_valid():
        form.save()
    else:
        messages.error(request, "The component could not be saved.")
    return redirect("components")


@staff_member_required
@require_POST
def component_delete(request, pk):
    Component.objects.filter(pk=pk).delete()
    messages.success(request, "Component deleted.")
    return redirect("components")


# ============================================================
# 4. WISHLIST & REVIEWS
# ============================================================

@login_required
def wishlist_view(request):
    items = WishlistItem.objects.filter(user=request.user).order_by('-added_at')
    return render(request, 'core/wishlist.html', {
        'items': items,
        'wishlist_count': get_wishlist_count(request), # <-- ADD THIS
    })

# Add this helper function near the top of views.py
def get_wishlist_count(request):
    if request.user.is_authenticated:
        return WishlistItem.objects.filter(user=request.user).count()
    return 0
@login_required
def add_to_wishlist(request, pk):
    component = get_object_or_404(Component, pk=pk)
    item, created = WishlistItem.objects.get_or_create(user=request.user, component=component)
    if created:
        messages.success(request, f"{component.name} added to wishlist.")
    else:
        item.delete()
        messages.info(request, f"{component.name} removed from wishlist.")
    return redirect(request.META.get('HTTP_REFERER', 'components'))


@login_required
@require_POST
def submit_review(request):
    rating_value = request.POST.get("rating", "").strip()
    comment = request.POST.get("comment", "").strip()
    component_id = request.POST.get("component_id", "").strip()

    # Validate rating
    try:
        rating = float(rating_value)
    except (TypeError, ValueError):
        messages.error(request, "Please select a valid rating.")
        return redirect(request.META.get("HTTP_REFERER", reverse("home")))

    if not 0.5 <= rating <= 5 or rating * 2 != int(rating * 2):
        messages.error(request, "Rating must be between 0.5 and 5 in half-star increments.")
        return redirect(request.META.get("HTTP_REFERER", reverse("home")))

    if not comment:
        messages.error(request, "Please write a comment.")
        return redirect(request.META.get("HTTP_REFERER", reverse("home")))

    # Determine whether this is a website or component review
    component = None

    if component_id:
        component = get_object_or_404(Component, pk=component_id)
        is_website = False
    else:
        is_website = True

    Review.objects.create(
        user=request.user,
        rating=rating,
        comment=comment,
        component=component,
        is_website_review=is_website,
    )

    messages.success(request, "Review submitted successfully.")

    if component:
        return redirect("component_detail", pk=component.pk)

    return redirect("home")



def website_reviews(request):
    reviews = Review.objects.filter(is_website_review=True).order_by('-created_at')
    avg_rating = round(sum(r.rating for r in reviews) / len(reviews), 1) if reviews else 0
    return render(request, 'core/website_reviews.html', {'reviews': reviews, 'avg_rating': avg_rating})


# ============================================================
# 5. CART & CHECKOUT
# ============================================================

def _get_cart(request):
    return request.session.get("cart", {})


def _save_cart(request, cart):
    request.session["cart"] = cart
    request.session.modified = True


def _cart_items(request):
    cart = _get_cart(request)
    items = []
    total = 0
    for pk_string, quantity in cart.items():
        try:
            component = Component.objects.get(pk=int(pk_string), stock_status="in_stock", is_active=True)
        except (Component.DoesNotExist, TypeError, ValueError):
            continue
        try:
            quantity = int(quantity)
        except (TypeError, ValueError):
            continue
        if quantity <= 0 or component.price is None: continue
        line_total = component.price * quantity
        total += line_total
        items.append({"component": component, "quantity": quantity, "line_total": line_total})
    return items, total


def add_to_cart(request, pk):
    if request.method != "POST":
        return redirect("component_detail", pk=pk)
    component = get_object_or_404(Component, pk=pk)
    if component.stock_status != "in_stock" or component.price is None or component.stock_quantity <= 0 or not component.is_active:
        messages.error(request, "This item is currently out of stock.")
        return redirect("component_detail", pk=pk)
    try:
        quantity = int(request.POST.get("quantity", 1))
    except (TypeError, ValueError):
        quantity = 1
    quantity = max(1, quantity)

    cart = _get_cart(request)
    current_quantity = int(cart.get(str(pk), 0))
    new_quantity = current_quantity + quantity

    if new_quantity > component.stock_quantity:
        new_quantity = component.stock_quantity
        messages.warning(request, f"Only {component.stock_quantity} of {component.name} are available.")
    if new_quantity > current_quantity:
        cart[str(pk)] = new_quantity
        _save_cart(request, cart)
        messages.success(request, f"Added {new_quantity - current_quantity} x {component.name} to cart.")
    else:
        messages.info(request, "You already have the maximum available stock in your cart.")
    if request.POST.get("buy_now"):
        return redirect("checkout")
    return redirect("cart")


def cart_view(request):
    items, total = _cart_items(request)
    return render(request, "core/cart.html", {"items": items, "total": total})


def cart_update(request, pk):
    if request.method == "POST":
        cart = _get_cart(request)
        action = request.POST.get("action", "update")
        if action == "remove":
            cart.pop(str(pk), None)
            messages.success(request, "Item removed from cart.")
        else:
            try:
                component = Component.objects.get(pk=pk)
                quantity = int(request.POST.get("quantity", 1))
                if quantity > component.stock_quantity:
                    quantity = component.stock_quantity
                    messages.warning(request, f"Only {component.stock_quantity} of {component.name} available.")
                if quantity > 0:
                    cart[str(pk)] = quantity
                else:
                    cart.pop(str(pk), None)
            except (TypeError, ValueError, Component.DoesNotExist):
                pass
        _save_cart(request, cart)
    return redirect("cart")


def checkout(request):
    items, total = _cart_items(request)
    if not items:
        messages.info(request, "Your cart is empty.")
        return redirect("cart")
    if request.method == "POST":
        form = CheckoutForm(request.POST)
        if form.is_valid():
            order = form.save(commit=False)
            if request.user.is_authenticated: order.user = request.user
            order.subtotal = total
            order.delivery_cost = 0
            order.total_price = total
            order.save()
            for item in items:
                component = item["component"]
                quantity = item["quantity"]
                OrderItem.objects.create(order=order, component=component, component_name=component.name,
                                         quantity=quantity, unit_price=component.price)
                component.stock_quantity = max(0, component.stock_quantity - quantity)
                if component.stock_quantity == 0 and component.stock_status == "in_stock": component.stock_status = "temporarily_out"
                component.save()

            subject = f"PROJECT DV - Receipt for Order #{order.pk}"
            from_email = settings.DEFAULT_FROM_EMAIL
            to_email = [order.email]
            order_items = [{'name': i['component'].name, 'quantity': i['quantity'], 'price': i['component'].price,
                            'total': i['line_total'],
                            'image_url': i['component'].image.url if i['component'].image else None} for i in items]
            html_content = render_to_string('core/email_receipt.html',
                                            {'order': order, 'items': order_items, 'total': total})
            try:
                msg = EmailMultiAlternatives(subject, "Thank you for your order.", from_email, to_email)
                msg.attach_alternative(html_content, "text/html")
                msg.send()
                messages.success(request, "Order placed and receipt sent to your email!")
            except Exception as e:
                print(f"Email failed: {e}")
                messages.warning(request, "Order placed, but the receipt email could not be sent.")
            _save_cart(request, {})
            return redirect("checkout_success", pk=order.pk)
    else:
        initial = {}
        if request.user.is_authenticated: initial["email"] = request.user.email
        form = CheckoutForm(initial=initial)
    return render(request, "core/checkout.html", {"form": form, "items": items, "total": total})


def checkout_success(request, pk):
    order = get_object_or_404(Order, pk=pk)
    return render(request, "core/checkout_success.html", {"order": order})


# ============================================================
# 6. KNOWLEDGE BASE & STAFF
# ============================================================

def knowledge(request, category=None):
    articles = Article.objects.filter(is_published=True)
    if category: articles = articles.filter(category=category)
    articles = articles.order_by("category", "title")
    category_display = dict(Article.CATEGORY_CHOICES).get(category) if category else None
    form = ArticleForm() if request.user.is_staff else None
    return render(request, "core/knowledge.html", {
        "articles": articles, "form": form,
        "current_category": category, "current_category_display": category_display,
    })


def article_detail(request, slug):
    article = get_object_or_404(Article, slug=slug, is_published=True)
    return render(request, "core/article_detail.html", {"article": article})


@staff_member_required
@require_POST
def article_add(request):
    form = ArticleForm(request.POST)
    if form.is_valid():
        form.save()
        messages.success(request, "Knowledge article published.")
    else:
        messages.error(request, "The article could not be saved.")
    return redirect("knowledge")


@staff_member_required
@require_POST
def article_delete(request, pk):
    Article.objects.filter(pk=pk).delete()
    messages.success(request, "Knowledge article deleted.")
    return redirect("knowledge")


@staff_member_required
def staff_dashboard(request):
    users = User.objects.all().order_by("-date_joined")
    return render(request, "core/staff_dashboard.html", {"users": users})


@staff_member_required
def staff_reset_password(request, user_id):
    if request.method == "POST":
        new_password = request.POST.get("new_password", "")
        if not new_password:
            messages.error(request, "Please provide a new password.")
            return redirect("user_dashboard")
        user = get_object_or_404(User, id=user_id)
        user.set_password(new_password)
        user.save()
        messages.success(request, f"Password for {user.username} has been reset.")
    return redirect("user_dashboard")


@staff_member_required
def staff_change_role(request, user_id):
    if request.method == "POST":
        if not request.user.is_superuser:
            messages.error(request, "Access denied. Only an administrator can change roles.")
            return redirect("user_dashboard")
        user = get_object_or_404(User, id=user_id)
        if user == request.user:
            messages.warning(request, "You cannot change your own status level.")
            return redirect("user_dashboard")
        new_role = request.POST.get("role")
        if new_role == "admin":
            user.is_staff = True;
            user.is_superuser = True
        elif new_role == "staff":
            user.is_staff = True;
            user.is_superuser = False
        else:
            user.is_staff = False;
            user.is_superuser = False
        user.save()
        messages.success(request, f"Status level for {user.username} updated to {new_role.upper()}.")
    return redirect("user_dashboard")


def build_lab(request):
    category_codes = ('frame', 'motor', 'fc', 'esc', 'camera', 'vtx', 'receiver', 'antenna', 'battery', 'propeller')
    parts_by_category = {code: [] for code in category_codes}
    components = Component.objects.filter(is_active=True).exclude(stock_status='out_of_stock').order_by('brand', 'name')
    for component in components:
        if component.category not in parts_by_category: continue
        parts_by_category[component.category].append({
            'id': component.pk, 'brand': component.brand, 'name': component.name,
            'price': str(component.price) if component.price is not None else None,
            'color': component.color, 'description': component.description,
            'stock_status': component.get_stock_status_display(),
        })
    return render(request, 'core/build_lab.html', {'parts_by_category': parts_by_category})


def global_search(request):
    query = request.GET.get('q', '')
    return redirect(f"/components/?q={query}")


@login_required
def user_profile(request):
    orders = Order.objects.filter(user=request.user).order_by('-created_at')
    return render(request, 'core/profile.html', {'orders': orders})