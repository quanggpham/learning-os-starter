# Reference solution (not served to the browser)

Faults:
1. `web` calls `http://localhost:8000` — localhost is web itself. Use the service name: `http://api:8000/`.
2. `web` is on `frontend`, `api` on `backend`: no shared network, so even `api` would not resolve.
   Attach `web` to `backend` (or both to one network).

```yaml
services:
  api:
    image: python:3.12-slim
    command: ["python", "-m", "http.server", "8000"]
    networks: [backend]
  web:
    image: curlimages/curl:8.11.1
    command: ["sh", "-c", "sleep 3; curl -fsS http://api:8000/ > /dev/null && echo OK"]
    networks: [backend]
networks:
  backend:
```

Note: `python -m http.server` binds all interfaces by default, so the listening address is not a fault here.
