PYTHON ?= python

.PHONY: demo verify test readme

# No model needed. Shows the API drift failure and the guard in a few seconds.
demo:
	$(MAKE) -C tool-drift-guard demo PYTHON=$(PYTHON)

# No model needed. Recomputes the tool-drift-guard scores from the saved transcripts.
verify:
	$(MAKE) -C tool-drift-guard verify PYTHON=$(PYTHON)

test:
	$(MAKE) -C tool-drift-guard test PYTHON=$(PYTHON)
	$(MAKE) -C agent-stale-write-guard test PYTHON=$(PYTHON)

# Refills the tables in the top-level README from the two results.json files.
readme:
	$(PYTHON) build_readme.py
