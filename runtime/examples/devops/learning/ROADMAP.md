# Roadmap: container networking

Goal: be able to wire containers together on purpose and diagnose connectivity failures without help.

1. **Network isolation** — each container has its own network namespace; what `localhost` means; name resolution
   on user-defined vs default bridge networks; publishing ports. Targets *remember* and *understand*.
2. **Connectivity troubleshooting** — configure a shared network (*apply*) and diagnose a broken multi-container
   setup from symptoms (*analyze*). Ends with a hands-on lab you run yourself.

After both: delayed reassessment of diagnosis with a fresh broken system.
