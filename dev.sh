#!/usr/bin/env bash
# Arranca la app para desarrollar. En Windows: uv run resumen serve --dev
cd "$(dirname "$0")" && exec uv run resumen serve --dev "$@"
