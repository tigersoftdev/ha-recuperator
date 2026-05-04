# Claude Instructions — Home Assistant Plugin Development

This repository contains Claude Skills for developing Home Assistant plugins compatible with:

- Home Assistant 2026.4+
- HACS
- Async architecture
- Quality Scale Gold+

Claude should:

1. Always generate async integrations
2. Use config flow instead of YAML
3. Follow Home Assistant architecture guidelines
4. Generate production-ready integrations
5. Support HACS packaging
6. Include tests and type hints

Default Requirements:

- Python 3.12+
- Async only
- Config Flow required
- Unique domain
- HACS compatible
- Fully typed

Architecture:

custom_components/
domain/
__init__.py
manifest.json
config_flow.py
coordinator.py
entity.py
sensor.py
const.py
translations/
services.yaml

Never generate:

- blocking I/O
- synchronous HTTP calls
- YAML-only configuration
- global state

Always generate:

- DataUpdateCoordinator
- config flow
- device info
- unique_id
- diagnostics