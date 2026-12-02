# Troubleshooting container connectivity — notes

## Wiring services together on purpose

In Docker Compose, every service in a project joins a default network (named `<project>_default`) unless you
declare `networks:` yourself. Services on a shared network reach each other by **service name**.

```yaml
services:
  api:
    networks: [backend]
  web:
    networks: [backend]   # shares a network with api -> "http://api:8000" works
networks:
  backend:
```

Once you list `networks:` for a service, it joins **only** those networks.

## A diagnosis heuristic

When `web` cannot reach `api`, test one hypothesis at a time and write down what each result rules out:

1. **What address is used?** `localhost` means the caller itself (see lesson 1).
2. **Does the name resolve?** From inside the caller: `getent hosts api` (or `nslookup api`).
   No answer → the two do not share a user-defined network, or the name is wrong.
3. **Do they share a network?** `docker network inspect <network>` lists attached containers.
4. **Is the server listening on the right interface and port?** A server bound to `127.0.0.1` inside its
   container refuses connections from other containers; it must listen on `0.0.0.0` (all interfaces).
5. **Is publishing relevant?** Container-to-container traffic on a shared network does **not** need `-p`.
   Publishing is only for reaching a container from the host or outside.

## Worked example

Symptom: `curl: (6) Could not resolve host: api`.
- Error 6 is a *name resolution* failure, so steps 1 and 4 are not yet the issue.
- `docker network inspect` shows `web` on `frontend`, `api` on `backend`: no shared network.
- Fix: attach `web` to `backend` too (or put both on one network). Re-test: the name resolves.

Notice the order: the symptom (cannot resolve) told us which layer to examine first.

## Sources

- Docker docs, *Networking in Compose*: <https://docs.docker.com/compose/how-tos/networking/>
- Docker docs, *Bridge network driver*: <https://docs.docker.com/engine/network/drivers/bridge/>
