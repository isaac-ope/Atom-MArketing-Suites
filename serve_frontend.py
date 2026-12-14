"""Simple HTTP server for frontend — binds to IPv4 to avoid Windows IPv6 issues."""
import http.server
import socketserver

PORT = 3000
Handler = http.server.SimpleHTTPRequestHandler

with socketserver.TCPServer(("127.0.0.1", PORT), Handler) as httpd:
    print(f"Serving frontend on http://127.0.0.1:{PORT}")
    httpd.serve_forever()
