from django.contrib.auth import login as auth_login
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.core.cache import cache
from django.shortcuts import redirect, render
from orders.models import Order

MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCK_SECONDS = 300  


def _get_client_ip(request):
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR', 'unknown')


class RateLimitedLoginView(auth_views.LoginView):
    template_name = 'accounts/login.html'

    def _cache_key(self, request):
        username = request.POST.get('username', '').strip().lower()
        ip = _get_client_ip(request)
        return f'login_attempts:{ip}:{username}'

    def dispatch(self, request, *args, **kwargs):
        if request.method == 'POST':
            attempts = cache.get(self._cache_key(request), 0)
            if attempts >= MAX_LOGIN_ATTEMPTS:
                form = self.get_form()
                form.add_error(
                    None,
                    'Забагато невдалих спроб входу. Спробуйте ще раз через 5 хвилин.',
                )
                return self.form_invalid(form)
        return super().dispatch(request, *args, **kwargs)

    def form_valid(self, form):
        cache.delete(self._cache_key(self.request))
        return super().form_valid(form)

    def form_invalid(self, form):
        if self.request.method == 'POST':
            key = self._cache_key(self.request)
            attempts = cache.get(key, 0)
            cache.set(key, attempts + 1, timeout=LOGIN_LOCK_SECONDS)
        return super().form_invalid(form)


def register(request):
    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            return redirect('catalog:product_list')
    else:
        form = UserCreationForm()
    return render(request, 'accounts/register.html', {'form': form})


@login_required
def profile(request):
    orders = (
        Order.objects.filter(user=request.user)
        .prefetch_related('items__product')
        .order_by('-created_at')
    )
    return render(request, 'accounts/profile.html', {'orders': orders})