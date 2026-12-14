"""Serve the actual public frontend, including generated documentation."""
import argparse
import functools
import http.server
from pathlib import Path
import socketserver
import subprocess

ROOT=Path(__file__).resolve().parent
parser=argparse.ArgumentParser()
parser.add_argument("--without-mermaid",action="store_true",help="Build text guides without downloading the pinned renderer")
args=parser.parse_args()
command=["node",str(ROOT/"scripts/build-docs.mjs")]
if not args.without_mermaid:command.append("--with-mermaid")
try:subprocess.run(command,cwd=ROOT,check=True)
except FileNotFoundError:raise SystemExit("Install Node.js 22+ to build the documentation before starting the frontend.") from None
except subprocess.CalledProcessError:raise SystemExit("Documentation build failed; fix the build or use --without-mermaid for an offline text build.") from None
handler=functools.partial(http.server.SimpleHTTPRequestHandler,directory=str(ROOT/"public"))
with socketserver.TCPServer(("127.0.0.1",3000),handler) as httpd:
    print("Serving app at http://127.0.0.1:3000 and docs at http://127.0.0.1:3000/docs/")
    httpd.serve_forever()
