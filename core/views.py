from django.contrib import messages
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login
from django.contrib.admin.views.decorators import staff_member_required
from django.views.decorators.http import require_POST
from django.db.models import Q
from django.contrib.auth.models import User
from .utils import generate_and_send_otp
from .models import EmailToken
from .forms import RegisterForm, ComponentForm, CheckoutForm, ArticleForm, OTPVerifyForm, PasswordResetVerifyForm, PasswordResetConfirmForm
from .models import Component, Order, OrderItem, Article


# ---------- core pages ----------

def home(request):
    return render(request, 'core/home.html')

# --- 1. REGISTRATION ---
def register(request):
    if request.user.is_authenticated:
        return redirect('home')
    if request.method == 'POST':
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.is_active = False  # User is inactive until verified
            user.save()

            generate_and_send_otp(user, 'register')
            request.session['pre_auth_user_id'] = user.id

            return redirect('verify_register')
    else:
        form = RegisterForm()
    return render(request, 'core/register.html', {'form': form})


def verify_register(request):
    user_id = request.session.get('pre_auth_user_id')
    if not user_id:
        return redirect('register')

    if request.method == 'POST':
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code']
            token = EmailToken.objects.filter(user_id=user_id, purpose='register', code=code).first()

            if token and token.is_valid():
                user = User.objects.get(id=user_id)
                user.is_active = True
                user.save()
                login(request, user, backend='core.backends.EmailBackend')
                del request.session['pre_auth_user_id']
                return redirect('home')
            else:
                form.add_error('code', 'Invalid or expired code.')
    else:
        form = OTPVerifyForm()

    return render(request, 'core/verify.html', {'form': form, 'title': 'Verify Account'})


# --- 2. LOGIN (WITH 2FA) ---
def custom_login(request):
    if request.user.is_authenticated:
        return redirect('home')

    if request.method == 'POST':
        # We reuse the EmailLoginForm you already have
        from .forms import EmailLoginForm
        form = EmailLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            generate_and_send_otp(user, 'login')
            request.session['pre_auth_user_id'] = user.id
            return redirect('verify_login')
    else:
        from .forms import EmailLoginForm
        form = EmailLoginForm()

    return render(request, 'core/login.html', {'form': form})


def verify_login(request):
    user_id = request.session.get('pre_auth_user_id')
    if not user_id:
        return redirect('login')

    if request.method == 'POST':
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code']
            token = EmailToken.objects.filter(user_id=user_id, purpose='login', code=code).first()

            if token and token.is_valid():
                user = User.objects.get(id=user_id)
                login(request, user, backend='core.backends.EmailBackend')
                del request.session['pre_auth_user_id']
                return redirect('home')
            else:
                form.add_error('code', 'Invalid or expired code.')
    else:
        form = OTPVerifyForm()

    return render(request, 'core/verify.html', {'form': form, 'title': '2FA Login'})


# --- 3. PASSWORD RESET (OTP) ---
def custom_password_reset(request):
    if request.method == 'POST':
        email = request.POST.get('email')
        user = User.objects.filter(email=email).first()
        if user:
            generate_and_send_otp(user, 'reset')
            request.session['reset_user_id'] = user.id
            return redirect('verify_reset')
        else:
            # Don't reveal if email exists for security
            return redirect('verify_reset')

    return render(request, 'core/reset_request.html')


def verify_reset(request):
    user_id = request.session.get('reset_user_id')
    if not user_id:
        return redirect('login')

    if request.method == 'POST':
        form = PasswordResetVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code']
            new_pass = form.cleaned_data['new_password']
            token = EmailToken.objects.filter(user_id=user_id, purpose='reset', code=code).first()

            if token and token.is_valid():
                user = User.objects.get(id=user_id)
                user.set_password(new_pass)
                user.save()
                token.delete()
                del request.session['reset_user_id']
                messages.success(request, "Password updated successfully. Please log in.")
                return redirect('login')
            else:
                form.add_error('code', 'Invalid or expired code.')
    else:
        form = PasswordResetVerifyForm()

    return render(request, 'core/reset_verify.html', {'form': form})


# NEW VIEW: Step 2 - Enter New Password
def custom_password_reset_confirm(request):
    user_id = request.session.get('reset_user_id')
    is_verified = request.session.get('reset_verified')

    # Security check: block users who haven't verified a code
    if not user_id or not is_verified:
        return redirect('password_reset')

    if request.method == 'POST':
        form = PasswordResetConfirmForm(request.POST)
        if form.is_valid():
            new_pass = form.cleaned_data['new_password']
            user = User.objects.get(id=user_id)
            user.set_password(new_pass)
            user.save()

            # Clear session data so it can't be reused
            del request.session['reset_user_id']
            del request.session['reset_verified']

            return redirect('login')
    else:
        form = PasswordResetConfirmForm()

    return render(request, 'core/reset_confirm.html', {'form': form})


# ---------- components ----------

def components(request, category=None):
    items = Component.objects.filter(is_active=True).exclude(stock_status='out_of_stock')

    # Which category is active? Query param wins over URL path.
    cat_q = request.GET.get('category', '').strip()
    active_category = cat_q or category
    if active_category:
        items = items.filter(category=active_category)

    # Search
    q = request.GET.get('q', '').strip()
    if q:
        items = items.filter(
            Q(name__icontains=q) |
            Q(brand__icontains=q) |
            Q(description__icontains=q)
        )

    # Brands (multi-select)
    selected_brands = request.GET.getlist('brand')
    if selected_brands:
        items = items.filter(brand__in=selected_brands)

    # Colors (multi-select)
    selected_colors = request.GET.getlist('color')
    if selected_colors:
        items = items.filter(color__in=selected_colors)

    # Price range
    min_price = request.GET.get('min_price', '').strip()
    max_price = request.GET.get('max_price', '').strip()
    if min_price:
        try:
            items = items.filter(price__gte=float(min_price))
        except ValueError:
            pass
    if max_price:
        try:
            items = items.filter(price__lte=float(max_price))
        except ValueError:
            pass

    # Sort
    sort = request.GET.get('sort', 'name')
    sort_map = {
        'name': ('category', 'brand', 'name'),
        'price_asc': ('price',),
        'price_desc': ('-price',),
        'newest': ('-created_at',),
    }
    items = items.order_by(*sort_map.get(sort, sort_map['name']))

    # Filters data for sidebar
    available_brands = (
        Component.objects.filter(is_active=True)
        .exclude(brand='')
        .values_list('brand', flat=True)
        .distinct()
        .order_by('brand')
    )
    available_colors = (
        Component.objects.filter(is_active=True)
        .exclude(color='')
        .values_list('color', flat=True)
        .distinct()
        .order_by('color')
    )

    form = ComponentForm() if request.user.is_staff else None
    cat_display = dict(Component.CATEGORY_CHOICES).get(active_category) if active_category else None

    return render(request, 'core/components.html', {
        'items': items,
        'form': form,
        'q': q,
        'current_category': active_category,
        'current_category_display': cat_display,
        'selected_brands': selected_brands,
        'selected_colors': selected_colors,
        'min_price': min_price,
        'max_price': max_price,
        'sort': sort,
        'available_brands': available_brands,
        'available_colors': available_colors,
    })


def component_detail(request, pk):
    qs = Component.objects.all()
    if not request.user.is_staff:
        qs = qs.exclude(stock_status='out_of_stock')
    item = get_object_or_404(qs, pk=pk)
    return render(request, 'core/component_detail.html', {'item': item})


@staff_member_required
@require_POST
def component_add(request):
    form = ComponentForm(request.POST, request.FILES)
    if form.is_valid():
        form.save()
    return redirect('components')


@staff_member_required
@require_POST
def component_delete(request, pk):
    Component.objects.filter(pk=pk).delete()
    return redirect('components')


# ---------- cart (session-based) ----------

def _get_cart(request):
    return request.session.get('cart', {})


def _save_cart(request, cart):
    request.session['cart'] = cart
    request.session.modified = True


def _cart_items(request):
    cart = _get_cart(request)
    items = []
    total = 0
    for pk_str, qty in cart.items():
        try:
            c = Component.objects.get(
                pk=int(pk_str), stock_status='in_stock', is_active=True
            )
        except Component.DoesNotExist:
            continue
        if not c.price:
            continue
        line = c.price * int(qty)
        total += line
        items.append({'component': c, 'quantity': int(qty), 'line_total': line})
    return items, total


def add_to_cart(request, pk):
    if request.method != 'POST':
        return redirect('component_detail', pk=pk)

    component = get_object_or_404(Component, pk=pk)

    if component.stock_status != 'in_stock' or not component.price or component.stock_quantity <= 0:
        messages.error(request, "This item is currently out of stock.")
        return redirect('component_detail', pk=pk)

    try:
        qty = int(request.POST.get('quantity', 1))
    except ValueError:
        qty = 1
    qty = max(1, qty)

    cart = _get_cart(request)
    current_qty = cart.get(str(pk), 0)
    new_qty = current_qty + qty

    if new_qty > component.stock_quantity:
        new_qty = component.stock_quantity
        messages.warning(request, f"Only {component.stock_quantity} of {component.name} are available.")

    if new_qty > current_qty:
        cart[str(pk)] = new_qty
        _save_cart(request, cart)
        messages.success(request, f"Added {new_qty - current_qty} x {component.name} to cart.")
    else:
        messages.info(request, f"You already have the maximum available stock in your cart.")

    # NEW LOGIC: Check if they clicked "Buy Now"
    if request.POST.get('buy_now'):
        return redirect('checkout')

    return redirect('cart')


def cart_view(request):
    items, total = _cart_items(request)
    return render(request, 'core/cart.html', {'items': items, 'total': total})


def cart_update(request, pk):
    if request.method == 'POST':
        cart = _get_cart(request)
        action = request.POST.get('action', 'update')

        if action == 'remove':
            cart.pop(str(pk), None)
            messages.success(request, "Item removed from cart.")
        else:
            try:
                component = Component.objects.get(pk=pk)
                qty = int(request.POST.get('quantity', 1))

                # Cap at available stock
                if qty > component.stock_quantity:
                    qty = component.stock_quantity
                    messages.warning(request, f"Only {component.stock_quantity} of {component.name} available.")

                if qty > 0:
                    cart[str(pk)] = qty
                else:
                    cart.pop(str(pk), None)
            except (ValueError, Component.DoesNotExist):
                pass

        _save_cart(request, cart)
    return redirect('cart')


# ---------- checkout ----------

def checkout(request):
    items, total = _cart_items(request)
    if not items:
        return redirect('cart')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)
        if form.is_valid():
            order = form.save(commit=False)
            if request.user.is_authenticated:
                order.user = request.user
            order.subtotal = total
            order.delivery_cost = 0
            order.total_price = total
            order.save()

            for item in items:
                c = item['component']
                qty = item['quantity']

                OrderItem.objects.create(
                    order=order,
                    component=c,
                    component_name=c.name,
                    quantity=qty,
                    unit_price=c.price,
                )

                # Decrement stock and auto-hide if it hits zero
                c.stock_quantity = max(0, c.stock_quantity - qty)
                if c.stock_quantity == 0 and c.stock_status == 'in_stock':
                    c.stock_status = 'temporarily_out'
                c.save()

            _save_cart(request, {})
            return redirect('checkout_success', pk=order.pk)
    else:
        initial = {}
        if request.user.is_authenticated:
            initial['email'] = request.user.email
        form = CheckoutForm(initial=initial)

    return render(request, 'core/checkout.html', {
        'form': form,
        'items': items,
        'total': total,
    })


def checkout_success(request, pk):
    order = get_object_or_404(Order, pk=pk)
    return render(request, 'core/checkout_success.html', {'order': order})


def knowledge(request, category=None):
    articles = Article.objects.filter(is_published=True)
    if category:
        articles = articles.filter(category=category)
    articles = articles.order_by('category', 'title')

    cat_display = dict(Article.CATEGORY_CHOICES).get(category) if category else None
    form = ArticleForm() if request.user.is_staff else None

    return render(request, 'core/knowledge.html', {
        'articles': articles,
        'form': form,
        'current_category': category,
        'current_category_display': cat_display,
    })


@staff_member_required
@require_POST
def article_add(request):
    form = ArticleForm(request.POST)
    if form.is_valid():
        form.save()
    return redirect('knowledge')


@staff_member_required
@require_POST
def article_delete(request, pk):
    Article.objects.filter(pk=pk).delete()
    return redirect('knowledge')


def article_detail(request, slug):
    article = get_object_or_404(Article, slug=slug, is_published=True)
    return render(request, 'core/article_detail.html', {'article': article})


def about(request):
    return render(request, 'core/about.html')

@staff_member_required
def staff_dashboard(request):
    users = User.objects.all().order_by('-date_joined')
    return render(request, 'core/staff_dashboard.html', {'users': users})

@staff_member_required
def staff_reset_password(request, user_id):
    if request.method == 'POST':
        new_password = request.POST.get('new_password')
        user = get_object_or_404(User, id=user_id)
        user.set_password(new_password)
        user.save()
        messages.success(request, f"Password for {user.username} has been reset.")
        return redirect('user_dashboard')
    return redirect('user_dashboard')

@staff_member_required
def staff_change_role(request, user_id):
    if request.method == 'POST':
        # Only superusers can change roles
        if not request.user.is_superuser:
            messages.error(request, "Access Denied. Only Admin can change status levels.")
            return redirect('user_dashboard')

        user = get_object_or_404(User, id=user_id)

        # Prevent superusers from accidentally demoting themselves
        if user == request.user:
            messages.warning(request, "You cannot change your own status level.")
            return redirect('staff_dashboard')

        new_role = request.POST.get('role')

        if new_role == 'admin':
            user.is_staff = True
            user.is_superuser = True
        elif new_role == 'staff':
            user.is_staff = True
            user.is_superuser = False
        else:
            user.is_staff = False
            user.is_superuser = False

        user.save()
        messages.success(request, f"Status level for {user.username} updated to {new_role.upper()}.")

    return redirect('user_dashboard')