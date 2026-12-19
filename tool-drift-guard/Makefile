PYTHON ?= python

.PHONY: reproduce test tasks report

# Runs all four cells against the endpoint in LLM_BASE_URL, then writes
# results.json, the chart and the README table.
reproduce: tasks
	$(PYTHON) -m eval.run
	$(PYTHON) -m eval.report

tasks:
	$(PYTHON) -m tasks.generate

report:
	$(PYTHON) -m eval.report

test:
	$(PYTHON) -m pytest -q
