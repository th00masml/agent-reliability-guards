PYTHON ?= python

.PHONY: reproduce test tasks report

# Runs the four conditions against the endpoint in LLM_BASE_URL, then writes
# results.json, runs/ and the generated parts of README.md.
reproduce: tasks
	$(PYTHON) -m eval.run
	$(PYTHON) -m eval.report

tasks:
	$(PYTHON) -m tasks.generate

report:
	$(PYTHON) -m eval.report

test:
	$(PYTHON) -m pytest -q
