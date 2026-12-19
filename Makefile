PYTHON ?= python

.PHONY: test readme

test:
	$(MAKE) -C tool-drift-guard test PYTHON=$(PYTHON)
	$(MAKE) -C agent-stale-write-guard test PYTHON=$(PYTHON)

# Refills the tables in the top-level README from the two results.json files.
readme:
	$(PYTHON) build_readme.py
