from django.http import HttpResponse


class DesktopHeaders:
    """Packaged file:// client uses bearer tokens, never credentialed CORS."""
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.headers.get('Origin') not in ('null', 'file://'):
            return self.get_response(request)
        response = HttpResponse(status=204) if request.method == 'OPTIONS' else self.get_response(request)
        response['Access-Control-Allow-Origin'] = request.headers['Origin']
        response['Access-Control-Allow-Headers'] = 'Authorization,Content-Type,Content-Range,Range,If-Range,X-LX-Client'
        response['Access-Control-Allow-Methods'] = 'GET, POST, PUT, DELETE, OPTIONS'
        response['Access-Control-Expose-Headers'] = 'Content-Range,ETag,Content-Length'
        response['Vary'] = 'Origin'
        return response
