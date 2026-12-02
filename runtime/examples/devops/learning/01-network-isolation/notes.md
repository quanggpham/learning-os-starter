# Network isolation and naming — notes

## Each container has its own network namespace

A Linux *network namespace* is an isolated copy of the network stack: its own interfaces, its own
routing table, its own port numbers and its own loopback interface (`lo`, `127.0.0.1`). Docker normally
gives every container its own network namespace.

Consequences:

- `localhost` inside a container means **that container**, not the host and not other containers.
- Two containers can both listen on port 80: each has its own port space.
- To reach the container from the host you must **publish** a port: `docker run -p 8080:80 ...`
  (host port 8080 → container port 80). `EXPOSE` in a Dockerfile only documents a port; it does not publish it.

## Finding other containers by name

| Network | Reach other containers by IP | By name |
|---|---|---|
| Default bridge (`bridge`) | yes | no (only with legacy `--link`) |
| User-defined bridge (`docker network create mynet`) | yes | yes, via Docker's embedded DNS |
| Different user-defined networks | no | no (isolated unless connected to both) |

Docker Compose creates a user-defined network for each project, which is why services can use each other's
service names.

## Mental model and its limits

Think of each container as a small computer with its own network card, plugged into a switch (the bridge).
The analogy breaks down quickly: containers share the host kernel, and Docker adds NAT and firewall rules
on the host. Use it for *reachability* questions, not performance or security reasoning.

## Sources

- Docker docs, *Bridge network driver*: <https://docs.docker.com/engine/network/drivers/bridge/>
- Linux manual, *network_namespaces(7)*: <https://man7.org/linux/man-pages/man7/network_namespaces.7.html>
- Docker docs, *Dockerfile reference* (EXPOSE): <https://docs.docker.com/reference/dockerfile/>
