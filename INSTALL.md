# Install on your Mac

1. Download `remote-job-agent.tar.gz` (from the Claude session) to `~/Downloads`.
2. In Terminal:

```bash
cd ~/Downloads && tar -xzf remote-job-agent.tar.gz && bash remote-job-agent/install.sh /Users/hafizabdullah/projects/remote-job-agent
```

The installer creates the folder if needed, **never overwrites existing files** (it lists any it kept),
checks `python3` ≥ 3.9, runs the offline tests and creates `data/jobs.db`.

If a run shows SSL certificate errors (python.org Python builds), run:

```bash
pip3 install --user certifi
```

Optional, to keep history: `cd ~/projects/remote-job-agent && git init && git add -A && git commit -m "Remote job agent"`
(`.gitignore` already keeps `data/`, `reports/`, `applications/`, `config/me.md` and `config/master_resume.md` private).

## Private files

`config/me.md` and `config/master_resume.md` hold your personal facts and are gitignored. Copy them into
`config/` of your local clone yourself (they are not in the GitHub repo).
