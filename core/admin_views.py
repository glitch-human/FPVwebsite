from django.shortcuts import render, redirect
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.generic.edit import FormView
from django.urls import reverse_lazy
from .forms import OTPVerifyForm
from .admin_forms import EmailAdminAuthenticationForm
from .models import EmailToken
from .utils import generate_and_send_otp

class AdminLoginView(FormView):
    template_name = 'admin/login.html'
    form_class = EmailAdminAuthenticationForm
    success_url = reverse_lazy('admin:index')

    @method_decorator(sensitive_post_parameters())
    @method_decorator(csrf_protect)
    @method_decorator(never_cache)
    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_staff:
            return redirect(self.success_url)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        user = form.get_user()
        if user.is_staff:
            generate_and_send_otp(user, 'admin_login')
            self.request.session['admin_pre_auth_id'] = user.id
            return redirect('admin_verify_otp')
        else:
            form.add_error(None, "You do not have permission to access the admin panel.")
            return self.form_invalid(form)

    def form_invalid(self, form):
        return super().form_invalid(form)

def admin_verify_otp(request):
    user_id = request.session.get('admin_pre_auth_id')
    if not user_id:
        return redirect('admin_login')

    if request.method == 'POST':
        form = OTPVerifyForm(request.POST)
        if form.is_valid():
            code = form.cleaned_data['code']
            token = EmailToken.objects.filter(user_id=user_id, purpose='admin_login', code=code).first()

            if token and token.is_valid():
                user = User.objects.get(id=user_id)
                login(request, user, backend='core.backends.EmailBackend')
                del request.session['admin_pre_auth_id']
                return redirect('admin:index')
            else:
                form.add_error('code', 'Invalid or expired code.')
    else:
        form = OTPVerifyForm()

    return render(request, 'core/verify.html', {'form': form, 'title': 'Admin 2FA Verification'})