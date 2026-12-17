from http.server import HTTPServer, SimpleHTTPRequestHandler

from app.settings import PORT

if __name__ == "__main__":
    HTTPServer(("", PORT), SimpleHTTPRequestHandler).serve_forever()
