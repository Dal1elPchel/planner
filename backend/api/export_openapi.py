import json
import logging
from pathlib import Path

from backend.api.main import app

logger = logging.getLogger(__name__)


def main() -> None:
    output_path = Path(__file__).resolve().parents[2] / "docs" / "openapi.json"
    output_path.write_text(
        json.dumps(app.openapi(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info("OpenAPI schema exported to %s", output_path.relative_to(Path.cwd()))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    main()
