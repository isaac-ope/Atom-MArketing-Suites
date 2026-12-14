"""Test script: verify dev-login endpoint works."""
import os, sys
os.environ['DATABASE_URL'] = 'sqlite:///./atom_marketing.db'
sys.path.insert(0, os.path.dirname(__file__))

# Fresh import
import importlib
import app.main
importlib.reload(app.main)
app = app.main.app

# Show all routes
print("=== App Routes ===")
for route in app.routes:
    if hasattr(route, 'methods'):
        print(f'  {route.methods} {route.path}')
    elif hasattr(route, 'app'):
        print(f'  [Included Router] {route.__class__.__name__}')

# Start server
import uvicorn
print("\n=== Starting server on port 8001 ===")
uvicorn.run(app, host="0.0.0.0", port=8001)
