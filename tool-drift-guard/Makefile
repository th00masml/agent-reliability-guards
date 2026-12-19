PYTHON ?= python

.PHONY: demo verify reproduce test tasks report

# No model needed: the old call against every API version, with and without the guard.
demo:
	$(PYTHON) demo.py

# No model needed: scores the saved transcripts again and compares with results.json.
verify:
	$(PYTHON) -m eval.verify

# Runs every cell against the endpoint in LLM_BASE_URL, then writes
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
