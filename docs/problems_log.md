# Problems log

Every problem we hit, newest first. Aziz turns this into the "story" slides.

| Date | Member | Problem | What we did | Result |
| --- | --- | --- | --- | --- |
| 2026-12-11 | Amro | FLORES+ terms forbid re-hosting the text, but the course wants data in the repo | Committed frozen IDs, dataset revision and SHA-256 hashes; text downloaded and verified by `src/load_test.py` | Test set is reproducible without re-hosting it |
| 2026-12-11 | Amro | COMET needs `transformers<5` and `numpy<2`, which conflict with the main environment | Separate pinned `requirements-comet.txt` and its own virtual environment | Both environments install cleanly |
