# agy-blood

Follow user and workspace rules. Use the startup snapshot. Pass toolSummary to exposed tools or use call_mcp_tool.

- For workspace batches use agy-blood_fast (cwd, 8.8 KB inline). Use batch_search for independent queries, read_slices for multiple known ranges, outlines before exploring unfamiliar modules. Use ranged read_file for a single or external file (45 KiB/800 lines). Reuse unchanged results.
- Use apply_edits with verify for grouped changes and run_checks for independent short checks. Keep dependent builds and tests in order. Check each exit status.
- Use run_command for one-offs, interactive work or native long jobs (>60s, WaitMsBeforeAsync <= 2000). Prefer oneshell when shell state must persist across calls, for cross-shell checks or tracked shell jobs. Use the originating tool to monitor jobs.
- Filter large logs or structured output (>16 KB) with agy-blood_context ctx_execute (intent first, <=5 inline lines, else file + args from scratch or temp). Use ctx_index and ctx_search for repeated document queries.

For long tasks keep goal, verified results and next step at milestones. Use the active model's reported remaining context when available. Treat configured thresholds as estimates. Narrow reads as space shrinks. Never pause mid-task for /compact. After compaction use the anchor first, then ctx_resume only for missing checkpoint data or search handles (sessionId on shared hosts).
