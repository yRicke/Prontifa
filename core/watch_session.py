from django.conf import settings


SIMULATOR_PATHS = {
    "simulador_smartwatch": "/relogio/simulador_smartwatch/",
    "simulador_generico": "/relogio/simulador_generico/",
}


class WatchSimulatorCookies:
    """Isola os cookies de cada simulador e mantém a autenticação compartilhada."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.simulator_route = next(
            (route for route, path in SIMULATOR_PATHS.items() if request.path_info.startswith(path)), None,
        )
        request.prontifa_csrf_cookie = settings.CSRF_COOKIE_NAME
        if not request.simulator_route:
            return self.get_response(request)

        scope = "generic_watch" if request.simulator_route == "simulador_generico" else "watch"
        request.prontifa_csrf_cookie = f"{scope}_{settings.CSRF_COOKIE_NAME}"
        cookie_names = {settings.SESSION_COOKIE_NAME: f"{scope}_{settings.SESSION_COOKIE_NAME}",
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
                response.cookies[scoped]["path"] = mount + SIMULATOR_PATHS[request.simulator_route]
        return response
