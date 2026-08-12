import http.server, socketserver, os

class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', '*')
        super().end_headers()
    def guess_type(self, path):
        p = path.lower()
        if p.endswith(('.jpg', '.jpeg')):
            return 'image/jpeg'
        if p.endswith('.png'):
            return 'image/png'
        return super().guess_type(path)
    def log_message(self, *a):
        pass

os.chdir(r'D:\test-video')
with socketserver.ThreadingHTTPServer(('127.0.0.1', 8765), Handler) as httpd:
    httpd.serve_forever()
