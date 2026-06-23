PYTHON ?= python3
API_HOST ?= 127.0.0.1
API_PORT ?= 8710
WEB_PORT ?= 5173

.PHONY: dev api web desktop-dev test

dev:
	$(PYTHON) scripts/dev.py --api-host $(API_HOST) --api-port $(API_PORT) --web-port $(WEB_PORT)

api:
	$(PYTHON) services/api/app/server.py --host $(API_HOST) --port $(API_PORT)

web:
	$(PYTHON) -m http.server $(WEB_PORT) --bind $(API_HOST) --directory apps/web/src

desktop-dev:
	$(PYTHON) scripts/desktop_dev.py

test:
	$(PYTHON) scripts/smoke_test.py
