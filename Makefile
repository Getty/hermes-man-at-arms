# hermes-man-at-arms
#
#   make test          pytest on the plugin code (no Hermes needed), then the Desktop page's tests
#   make test-desktop  node --test tests/desktop; needs node >= 24 and a Hermes checkout (MAN_AT_ARMS_PIN=<dir>,
#                      default .dev/hermes-agent from `make dev-env`); skipped, and said so, without them
#   make dev-env       clone Hermes at the pinned commit into .dev/ (only for the Desktop tests)
#
# PYTHON may be any interpreter with pytest and PyYAML or ruamel.yaml: make test PYTHON=...
PYTHON ?= python3
HERMES_REF  := 364f6582025d4c9c85690e1030924699f175b02d
HERMES_REPO ?= https://github.com/NousResearch/hermes-agent.git

.PHONY: test test-desktop dev-env

test:
	$(PYTHON) -m pytest -q
	$(MAKE) --no-print-directory test-desktop

test-desktop:
	@if ! command -v node >/dev/null 2>&1; then \
	  echo "SKIPPED: the Desktop page's tests did not run: no node on PATH (Node >= 24 needed)"; \
	elif [ -z "$(MAN_AT_ARMS_PIN)" ] && [ ! -d .dev/hermes-agent ]; then \
	  echo "SKIPPED: the Desktop page's tests did not run: no Hermes checkout (make dev-env or MAN_AT_ARMS_PIN=<dir>)"; \
	else \
	  node --test 'tests/desktop/*.test.mjs'; \
	fi

dev-env:
	mkdir -p .dev
	test -d .dev/hermes-agent || git clone --quiet "$(HERMES_REPO)" .dev/hermes-agent
	git -C .dev/hermes-agent checkout --quiet "$(HERMES_REF)"
