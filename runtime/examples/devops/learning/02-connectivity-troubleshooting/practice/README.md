# Lab: the broken compose file

`compose.yaml` in this folder starts two services. `web` should fetch a page from `api` and print `OK`.
It does not. Your task: find **every** fault, explain how you found it, and fix the file.

## Safety and cleanup

- Running the lab is optional; you can solve it by reading. Learning OS never runs it for you.
- If you run it, use your own terminal in this folder: `docker compose up` and, afterwards, `docker compose down`.
- It uses two public images (`python:3.12-slim`, `curlimages/curl:8.11.1`), needs no privileges, mounts no host
  folders and publishes no ports.

## What to submit (in the portal or to your agent)

1. The symptom(s) you observed or predicted.
2. Each hypothesis you tested and what the result ruled out.
3. Your corrected `compose.yaml`.

Success criteria: both faults are identified with a reason, and the corrected file would print `OK`.
