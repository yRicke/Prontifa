from django.conf import settings


SIMULATOR_PATH = "/relogio/simulador/"


class WatchSimulatorCookies:
    """Dá ao simulador cookies próprios sem duplicar autenticação, CSRF ou regras da API."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.is_watch_simulator = request.path_info.startswith(SIMULATOR_PATH)
        request.prontifa_csrf_cookie = settings.CSRF_COOKIE_NAME
        if not request.is_watch_simulator:
            return self.get_response(request)

        request.prontifa_csrf_cookie = f"watch_{settings.CSRF_COOKIE_NAME}"
        cookie_names = {settings.SESSION_COOKIE_NAME: f"watch_{settings.SESSION_COOKIE_NAME}",
                        settings.CSRF_COOKIE_NAME: request.prontifa_csrf_cookie}
        for normal, scoped in cookie_names.items():
            request.COOKIES.pop(normal, None)
            if scoped in request.COOKIES:
                request.COOKIES[normal] = request.COOKIES[scoped]

        response = self.get_response(request)
        mount = request.path.removesuffix(request.path_info)
        for normal, scoped in cookie_names.items():
            if normal in response.cookies:
                cookie = response.cookies.pop(normal)
                response.cookies[scoped] = cookie.value
                response.cookies[scoped].update(cookie)
                response.cookies[scoped]["path"] = mount + SIMULATOR_PATH
        return response
