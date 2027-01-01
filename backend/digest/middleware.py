class NoCacheFrontendMiddleware:
    """Prevent stale browser caching of HTML, CSS, and JS files."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        path = request.path
        if path == "/" or path.startswith("/css/") or path.startswith("/js/"):
            response["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response["Pragma"] = "no-cache"
        return response
