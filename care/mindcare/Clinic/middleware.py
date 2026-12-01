from django.shortcuts import redirect
from .models import TwoFactorDevice


class TwoFactorGateMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info not in ('/login/', '/login/two-factor/', '/logout/'):
            user = getattr(request, 'user', None)
            if user and user.is_authenticated:
                try:
                    device = user.two_factor_device
                except TwoFactorDevice.DoesNotExist:
                    device = None
                if device and device.is_confirmed and request.session.get('two_factor_verified_user_id') != user.pk:
                    request.session.setdefault('pending_2fa_user_id', user.pk)
                    request.session.setdefault('pending_2fa_next', request.get_full_path())
                    return redirect('two_factor_login')
        return self.get_response(request)
